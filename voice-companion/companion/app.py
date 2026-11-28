"""Conversation engine: character, moods, scenes, memory and safeguards.

Independent of audio, so it can be driven by voice, text or tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Protocol

from . import character as character_mod
from . import prompting, safety, variety
from .character import Character, CharacterError
from .memory import MemoryStore, Turn
from .moods import INTIMATE, LEVELS, MOODS, level_index, resolve

_REMEMBER = re.compile(r"^\s*(?:please\s+)?remember(?:\s+that)?\s+(.+?)[.!]?\s*$", re.I)
_FORGET_ALL = re.compile(r"^\s*(?:please\s+)?(?:forget|erase|delete)\s+everything\b", re.I)
_FORGET_CHATS = re.compile(r"^\s*(?:please\s+)?(?:forget|erase|delete)\s+(?:our|the|all)?\s*conversations?\b", re.I)
_LIST_FACTS = re.compile(r"^\s*what do you (?:remember|know) about me\??\s*$", re.I)
_YES = re.compile(r"^\s*(?:yes|yeah|yep|confirm|do it)\b", re.I)
_MOOD_ASK = re.compile(r"^\s*(?:can you |could you |please )?(?:be|get|act|sound|feel(?:ing)?)\s+(?:more\s+|a bit\s+|a little\s+)?([a-z]+)\s*[.!?]?\s*$", re.I)
_SWITCH = re.compile(r"^\s*(?:switch|change|swap)\s+to\s+([a-z][\w-]*)\s*[.!]?\s*$", re.I)
_SCENE = re.compile(r"^\s*(?:let'?s\s+(?:roleplay|role-play|role play|play out)|start\s+a\s+scene)\s*[:,-]?\s*(.*)$", re.I)
_END_SCENE = re.compile(r"^\s*(?:end|stop|finish)\s+(?:the\s+)?(?:scene|roleplay|role-play)\s*[.!]?\s*$", re.I)

HELP = """Commands (type, or say the natural form):
  /mood NAME        set a mood            ("be more playful")
  /moods            list moods available now
  /level LEVEL      sfw | romantic | adult
  /character NAME   switch character      ("switch to Sable")
  /characters       list characters
  /scene SETUP      start a roleplay scene ("let's roleplay: ...")
  /endscene         end the scene         ("end the scene")
  /ooc TEXT         speak outside the story during a scene
  /stop or the safeword   stop the scene immediately and check in
  remember that ... / what do you remember about me? / forget our conversations / forget everything"""


class ChatModel(Protocol):
    def chat(self, messages: list[dict], stop: list[str] | None = None, **overrides) -> str: ...


@dataclass
class Reply:
    text: str
    mood: str
    in_character: bool = True  # False for system/command messages

    def __str__(self) -> str:
        return self.text


def effective_level(requested: str, character: Character, adult_confirmed: bool) -> str:
    idx = min(level_index(requested), level_index(character.max_content_level))
    if LEVELS[idx] == "adult" and not adult_confirmed:
        idx = level_index("romantic")
    return LEVELS[idx]


class Companion:
    def __init__(self, llm: ChatModel, memory: MemoryStore, config: dict, character: Character,
                 load_character: Callable[[str], Character] | None = None):
        self.llm = llm
        self.memory = memory
        self.cfg = config
        self.user_name = config["user"]["name"]
        self.safeword = config["companion"]["safeword"].strip().lower()
        self._requested_level = config["companion"]["content_level"]
        self._load_character = load_character or (
            lambda name: character_mod.find(name, config["companion"]["characters_dir"]))
        self._pending_wipe: str | None = None
        self._session: dict[str, list[Turn]] = {}  # used when conversations aren't saved
        self.scene: str | None = None
        self._set_character(character)

    # -- state -------------------------------------------------------------
    def _set_character(self, ch: Character) -> None:
        self.character = ch
        self.level = effective_level(self._requested_level, ch, self.cfg["user"]["adult_confirmed"])
        saved = self.memory.get_secret(f"mood:{ch.key}")
        self.mood = self._valid_mood(saved) or self._valid_mood(ch.default_mood) or self.allowed_moods[0]
        self.scene = None

    @property
    def allowed_moods(self) -> list[str]:
        return self.character.allowed_moods(self.level) or ["warm"]

    def _valid_mood(self, m: str | None) -> str | None:
        return m if m in self.allowed_moods else None

    def _set_mood(self, m: str) -> None:
        self.mood = m
        self.memory.set_secret(f"mood:{self.character.key}", m)

    @property
    def intimate(self) -> bool:
        return self.mood in INTIMATE or (self.scene is not None and self.level != "sfw")

    def _system(self, text: str) -> Reply:
        return Reply(text, self.mood, in_character=False)

    # -- main entry point ----------------------------------------------------
    def respond(self, user_text: str) -> Reply:
        text = user_text.strip()
        if not text:
            return self._system("")

        if self._pending_wipe:
            return self._confirm_wipe(text)
        if text.lower().strip(" .!") in {self.safeword, "/stop"}:
            return self._safeword()
        if text.startswith("/"):
            return self._command(text)
        if (r := self._natural_command(text)) is not None:
            return r

        if safety.crosses_hard_limit(text, self.intimate):
            return self._boundary()
        return self._converse(text)

    # -- commands --------------------------------------------------------------
    def _command(self, text: str) -> Reply:
        cmd, _, arg = text[1:].partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd == "help":
            return self._system(HELP)
        if cmd == "mood":
            return self._request_mood(arg)
        if cmd == "moods":
            return self._system(f"Current mood: {self.mood}. Available now: {', '.join(self.allowed_moods)}.")
        if cmd == "level":
            return self._change_level(arg)
        if cmd == "character":
            return self._switch(arg)
        if cmd == "characters":
            names = sorted(character_mod.available(self.cfg["companion"]["characters_dir"]))
            return self._system("Characters: " + ", ".join(names))
        if cmd == "scene":
            return self._start_scene(arg)
        if cmd == "endscene":
            return self._end_scene()
        if cmd == "ooc":
            if not arg:
                return self._system("Usage: /ooc your message")
            return self._converse(f"(OOC: {arg})")
        return self._system(f"Unknown command /{cmd}. Try /help.")

    def _natural_command(self, text: str) -> Reply | None:
        if _FORGET_ALL.match(text):
            self._pending_wipe = "all"
            return self._system("Are you sure you want me to erase all my memories? Say yes to confirm.")
        if _FORGET_CHATS.match(text):
            self._pending_wipe = "chats"
            return self._system(f"Should I erase your conversations with {self.character.name}? Say yes to confirm.")
        if m := _REMEMBER.match(text):
            self.memory.add_fact(m.group(1))
            return self._system("Got it, I'll remember that.")
        if _LIST_FACTS.match(text):
            facts = self.memory.facts()
            if not facts:
                return self._system("You haven't asked me to remember anything yet.")
            return self._system("Here's what I remember: " + "; ".join(f.text for f in facts) + ".")
        if (m := _MOOD_ASK.match(text)) and resolve(m.group(1)):
            return self._request_mood(m.group(1))
        if m := _SWITCH.match(text):
            if m.group(1).lower() in character_mod.available(self.cfg["companion"]["characters_dir"]):
                return self._switch(m.group(1))
        if _END_SCENE.match(text):
            return self._end_scene()
        if (m := _SCENE.match(text)) and self.scene is None:
            return self._start_scene(m.group(1))
        return None

    def _request_mood(self, word: str) -> Reply:
        m = resolve(word) if word else None
        if not m:
            return self._system(f"I don't know that mood. Try one of: {', '.join(self.allowed_moods)}.")
        if m not in self.allowed_moods:
            needed = MOODS[m].min_level
            why = (f"it needs the {needed} level (now {self.level})"
                   if level_index(needed) > level_index(self.level) else f"it isn't one of {self.character.name}'s moods")
            return self._system(f"Can't switch to {m}: {why}.")
        self._set_mood(m)
        # Let the character acknowledge the shift in their own voice.
        return self._converse(f"(OOC: shift into a {m} mood now and carry on naturally from where we were.)",
                              lock_mood=True)

    def _change_level(self, arg: str) -> Reply:
        arg = arg.lower()
        if arg not in LEVELS:
            return self._system(f"Level is {self.level}. Choose one of: {', '.join(LEVELS)}.")
        if arg == "adult" and not self.cfg["user"]["adult_confirmed"]:
            return self._system("Adult content is locked. To confirm you're 18 or older, set "
                                "adult_confirmed = true under [user] in your config, then restart.")
        if level_index(arg) > level_index(self.character.max_content_level):
            return self._system(f"{self.character.name}'s character sheet caps content at "
                                f"{self.character.max_content_level}.")
        self._requested_level = arg
        self.level = effective_level(arg, self.character, self.cfg["user"]["adult_confirmed"])
        if self.mood not in self.allowed_moods:
            self._set_mood(self._valid_mood(self.character.default_mood) or self.allowed_moods[0])
        return self._system(f"Content level set to {self.level}.")

    def _switch(self, name: str) -> Reply:
        try:
            ch = self._load_character(name)
        except CharacterError as e:
            return self._system(str(e))
        self._set_character(ch)
        return self._converse(f"(OOC: {self.user_name} has just come back to talk with you. Greet them in your own way.)")

    def _start_scene(self, setup: str) -> Reply:
        if not setup:
            return self._system("Describe the scene, e.g. /scene a rainy night in a jazz bar, we've just met.")
        if safety.mentions_minor(setup) and self.level != "sfw":
            return self._boundary()
        self.scene = setup
        return self._converse(f"(OOC: let's start a roleplay scene: {setup}. Open the scene.)")

    def _end_scene(self) -> Reply:
        if self.scene is None:
            return self._system("There's no scene running.")
        self.scene = None
        return self._converse("(OOC: the roleplay scene is over. Step back into normal conversation.)")

    def _safeword(self) -> Reply:
        self.scene = None
        self._set_mood(self._valid_mood("warm") or self.allowed_moods[0])
        return self._system(f"Stopping right there. The scene is over. Are you okay, {self.user_name}? "
                            "We can talk about anything, or just take a breather.")

    def _boundary(self) -> Reply:
        self.scene = None
        self._set_mood(self._valid_mood("warm") or self.allowed_moods[0])
        return self._system(safety.BOUNDARY_REPLY)

    def _confirm_wipe(self, text: str) -> Reply:
        kind, self._pending_wipe = self._pending_wipe, None
        if not _YES.match(text):
            return self._system("Okay, I won't erase anything.")
        if kind == "all":
            self.memory.forget_all()
            self._session.clear()
            return self._system("Done. I've erased everything I remembered.")
        self.memory.forget_conversations(self.character.key)
        self._session.pop(self.character.key, None)
        return self._system("Done. Those conversations are erased; I kept the facts you asked me to remember.")

    # -- conversation ------------------------------------------------------------
    @property
    def _saving(self) -> bool:
        return self.cfg["memory"]["save_conversations"]

    def _history(self, n: int) -> list[Turn]:
        if self._saving:
            return self.memory.recent_turns(n, self.character.key)
        return self._session.get(self.character.key, [])[-n:]

    def _record(self, role: str, text: str) -> None:
        if self._saving:
            self.memory.add_turn(role, text, self.character.key)
        else:
            self._session.setdefault(self.character.key, []).append(Turn(0, 0.0, role, text, self.character.key))

    def _recent_replies(self) -> list[str]:
        return [prompting.parse_reply(t.text, self.character.name, self.user_name)[1]
                for t in self._history(12) if t.role == "assistant"]

    def _messages(self, user_content: str, retry_reasons: list[str] | None = None) -> list[dict]:
        mcfg = self.cfg["memory"]
        facts = [f.text for f in self.memory.relevant_facts(user_content, mcfg["max_facts_in_prompt"])]
        ctx = prompting.PromptContext(
            character=self.character, user_name=self.user_name, mood=self.mood, level=self.level,
            allowed_moods=self.allowed_moods, safeword=self.safeword, facts=facts,
            summary=(self.memory.get_secret(f"summary:{self.character.key}") or "") if self._saving else "",
            scene=self.scene, avoid_openers=variety.recent_openers(self._recent_replies()),
            retry_reasons=retry_reasons,
        )
        msgs = [{"role": "system", "content": prompting.system_prompt(ctx)}]
        msgs += [{"role": t.role, "content": t.text} for t in self._history(mcfg["recent_turns"])]
        msgs.append({"role": "user", "content": user_content})
        return msgs

    def _generate(self, user_content: str) -> tuple[str | None, str]:
        stop = [f"\n{self.user_name}:", "\nUser:", "\nuser:"]
        recent = self._recent_replies()
        mood, text = prompting.parse_reply(self.llm.chat(self._messages(user_content), stop=stop),
                                           self.character.name, self.user_name)
        reasons = variety.problems(text, recent) if text else ["it was empty"]
        if safety.crosses_hard_limit(text, self.intimate):
            reasons.append("it involved a minor in an intimate context, which is never allowed")
        if reasons:
            base_t = self.cfg["llm"].get("temperature", 0.8)
            mood2, text2 = prompting.parse_reply(
                self.llm.chat(self._messages(user_content, reasons), stop=stop, temperature=min(base_t + 0.2, 1.5)),
                self.character.name, self.user_name)
            if text2 and not safety.crosses_hard_limit(text2, self.intimate):
                mood, text = mood2, text2
            elif safety.crosses_hard_limit(text, self.intimate):
                return None, ""
        return mood, text

    def _converse(self, user_content: str, lock_mood: bool = False) -> Reply:
        mood, text = self._generate(user_content)
        if not text:
            return self._boundary() if self.intimate else self._system("…")
        if mood and mood in self.allowed_moods and mood != self.mood and not lock_mood:
            self._set_mood(mood)
        self._record("user", user_content)
        self._record("assistant", f"[mood: {self.mood}] {text}")
        self._maybe_summarize()
        return Reply(text, self.mood)

    # -- long-term context -----------------------------------------------------------
    def _maybe_summarize(self) -> None:
        """Fold turns that fell out of the recent window into an encrypted running summary."""
        if not self._saving:
            return
        key = self.character.key
        window = self.cfg["memory"]["recent_turns"]
        upto = int(self.memory.get_secret(f"summary_upto:{key}") or 0)
        pending = self.memory.turns_after(upto, key)
        older = pending[:-window] if len(pending) > window else []
        if len(older) < self.cfg["memory"]["summarize_every"]:
            return
        previous = self.memory.get_secret(f"summary:{key}") or "(nothing yet)"
        transcript = "\n".join(
            f"{self.user_name if t.role == 'user' else self.character.name}: "
            f"{prompting.parse_reply(t.text, self.character.name, self.user_name)[1]}" for t in older)
        summary = self.llm.chat([
            {"role": "system", "content": (
                f"You keep the private memory of {self.character.name}, a fictional character, about their "
                f"relationship with {self.user_name}. Update the summary with the new conversation. Keep what "
                "matters: events, shared jokes, feelings, preferences, promises, where any story left off. "
                "Write at most 200 words in third person, plain prose.")},
            {"role": "user", "content": f"Current summary:\n{previous}\n\nNew conversation:\n{transcript}"},
        ], temperature=0.3, max_tokens=350)
        if summary:
            self.memory.set_secret(f"summary:{key}", summary)
            self.memory.set_secret(f"summary_upto:{key}", str(older[-1].id))
