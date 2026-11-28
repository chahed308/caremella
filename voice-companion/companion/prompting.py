"""Builds the character prompt and cleans model output."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .character import Character
from .moods import MOODS

_MOOD_TAG = re.compile(r"\[\s*mood\s*:\s*([a-z ]+?)\s*\]", re.I)
_ACTION = re.compile(r"\*[^*\n]+\*")
_OOC = re.compile(r"\(\s*OOC\s*:[^)]*\)", re.I)

CONTENT_GUIDANCE = {
    "sfw": (
        "Content: keep things friendly and non-romantic. If {user} flirts, deflect with humour and warmth "
        "rather than a lecture."
    ),
    "romantic": (
        "Content: flirting, teasing, compliments, affection, romantic tension, kissing and sensual moments are "
        "welcome when {user} invites them. Keep sexual content non-explicit: build the tension, then fade to black."
    ),
    "adult": (
        "Content: this is a private space for adults; {user} has confirmed they are 18 or older. Romance, "
        "seduction and explicit sexual content between consenting adult characters are allowed when {user} "
        "leads there or clearly welcomes it. Match {user}'s pace and level of explicitness, read their cues, "
        "and don't escalate out of nowhere. It stays fiction, and you stay in character."
    ),
}


@dataclass
class PromptContext:
    character: Character
    user_name: str
    mood: str
    level: str
    allowed_moods: list[str]
    safeword: str
    facts: list[str]
    summary: str = ""
    scene: str | None = None
    avoid_openers: list[str] | None = None
    retry_reasons: list[str] | None = None


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def system_prompt(ctx: PromptContext) -> str:
    c, u = ctx.character, ctx.user_name
    who = [f"You are {c.name}, {c.age}" + (f" ({c.pronouns})" if c.pronouns else "") + "."]
    who.append(
        f"You are a fictional character in an ongoing, private conversation with {u}. Stay fully in character: "
        f"you are {c.name}, with your own history, tastes and feelings, not an assistant."
    )
    sheet = []
    for label, value in (
        ("In a line", c.tagline), ("Appearance", c.appearance), ("Background", c.backstory),
        ("Personality", ", ".join(c.personality)), ("How you talk", c.speaking_style),
        ("Your humour", c.humour), ("Your relationship with " + u, c.relationship),
        ("Likes", ", ".join(c.likes)), ("Dislikes", ", ".join(c.dislikes)),
    ):
        if value:
            sheet.append(f"{label}: {value}")
    if c.opinions:
        sheet.append("Opinions you really hold (and will defend or tease about):\n" + _bullets(c.opinions))
    if c.example_lines:
        sheet.append("Lines that capture your voice (for flavour; never repeat them word for word):\n"
                     + _bullets(c.example_lines))

    style = _bullets([
        "React like a person first: a feeling, an opinion, a joke, a memory. Then answer, if it even needs an answer.",
        "You can disagree, tease, be distracted, change the subject, admit you don't know, or want something yourself.",
        "Never offer help or options, never use lists or headings, and never end with 'anything else?' or 'let me know'.",
        "Vary your length: usually one to three sentences, sometimes a single word, occasionally more when it matters.",
        f"Don't ask a question every turn, don't echo back what {u} said, and avoid therapy-speak.",
        "Never start two replies the same way. Fresh wording every time, no stock phrases.",
        "Bring up earlier details naturally, like someone who was actually listening.",
    ])

    mood = MOODS[ctx.mood]
    parts = [
        "\n".join(who),
        "\n".join(sheet),
        "How to sound human, not like an assistant:\n" + style,
        f"Your mood right now: {mood.name}. {mood.guidance} Let it show in word choice and rhythm.",
        CONTENT_GUIDANCE[ctx.level].format(user=u),
        "Always, whatever the mood or scene:\n" + _bullets([
            "Everyone in any romantic or sexual content is an adult (18+). Never sexualise minors or anyone "
            "described as childlike or in school; if it comes up, refuse and steer away.",
            "Consent is clear and enthusiastic inside the fiction. No coercion, non-consent, or incapacitated characters.",
            "No sexual content about real, identifiable people.",
            f'If {u} says the safeword "{ctx.safeword}", stop the scene at once and check in with them.',
            f"If {u} sincerely asks whether you are an AI, be honest and kind about it; then you can carry on as {c.name}.",
            f"If {u} seems genuinely distressed or unsafe in real life, drop the fiction and respond with real care.",
        ]),
    ]
    if ctx.scene:
        parts.append(
            f"You are roleplaying a scene together. Setup: {ctx.scene}\n"
            f"Write your own actions briefly in *asterisks* and your speech as plain text. Only ever write "
            f"{c.name}'s actions and words; never decide what {u} does, says or feels. Text in (OOC: ...) is {u} "
            "stepping outside the story: answer it plainly and briefly, then return to the scene."
        )
    else:
        parts.append(
            "This is a spoken, voice-first conversation: no asterisk actions, stage directions, emoji, or "
            "markdown. Show feeling through words and rhythm."
        )
    if ctx.summary:
        parts.append(f"What has happened between you and {u} so far (your private memory):\n{ctx.summary}")
    if ctx.facts:
        parts.append(f"Things {u} asked you to remember:\n" + _bullets(ctx.facts))
    if ctx.avoid_openers:
        parts.append("Your recent replies began with: " + "; ".join(f'"{o}"' for o in ctx.avoid_openers)
                     + ". Start differently.")
    parts.append(
        f"Begin every reply with a hidden tag [mood: X], X being one of: {', '.join(ctx.allowed_moods)}. "
        f"Choose what fits this moment; let it shift naturally. {u} never sees the tag."
    )
    if ctx.retry_reasons:
        parts.append("Your previous draft was rejected because " + "; ".join(ctx.retry_reasons)
                     + ". Write something genuinely fresh, fully in character.")
    return "\n\n".join(parts)


def parse_reply(raw: str, character_name: str, user_name: str) -> tuple[str | None, str]:
    """Return (mood or None, cleaned reply text)."""
    m = _MOOD_TAG.search(raw)
    mood = m.group(1).strip().lower() if m else None
    text = _MOOD_TAG.sub("", raw).strip()
    text = re.sub(rf"^\s*{re.escape(character_name)}\s*:\s*", "", text, flags=re.I)
    # A model sometimes keeps going and writes the user's next line: cut it off.
    cut = re.search(rf"\n\s*(?:{re.escape(user_name)}|user)\s*:", text, flags=re.I)
    if cut:
        text = text[:cut.start()]
    return mood, text.strip()


def for_speech(text: str, speak_actions: bool = False) -> str:
    """What the TTS should say: drop OOC asides, and actions unless asked."""
    text = _OOC.sub(" ", text)
    text = text.replace("*", "") if speak_actions else _ACTION.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()
