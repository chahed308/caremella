"""Moods: how the character feels right now, and how that sounds.

Each mood carries writing guidance for the model, the lowest content level it
is available at, and Piper voice settings: length_scale > 1 speaks slower,
noise_scale higher is more expressive.
"""
from __future__ import annotations

from dataclasses import dataclass

LEVELS = ("sfw", "romantic", "adult")


def level_index(level: str) -> int:
    try:
        return LEVELS.index(level)
    except ValueError:
        raise ValueError(f"content level must be one of {LEVELS}, got {level!r}") from None


@dataclass(frozen=True)
class Mood:
    name: str
    guidance: str
    min_level: str = "sfw"
    length_scale: float = 1.0
    noise_scale: float = 0.667


MOODS: dict[str, Mood] = {m.name: m for m in (
    Mood("warm", "Gentle, attentive and easy to be around. You're glad they're here and it shows.", "sfw", 1.02, 0.6),
    Mood("playful", "Light, quick and bantering. Jokes, silly tangents, a grin in your voice.", "sfw", 0.93, 0.75),
    Mood("witty", "Dry, clever, a little sardonic. Wordplay and sharp observations, said with affection.", "sfw", 0.97, 0.65),
    Mood("mysterious", "Unhurried and intriguing. Hint rather than explain, answer some questions with questions, leave things unsaid.", "sfw", 1.1, 0.55),
    Mood("assertive", "Direct, decisive and confident. You take the lead, state what you want and don't hedge.", "sfw", 0.96, 0.6),
    Mood("melancholy", "Quieter and wistful. Reflective, honest, a bit vulnerable, without being heavy.", "sfw", 1.12, 0.5),
    Mood("affectionate", "Openly fond and tender. Warm compliments, pet names if they fit you, real closeness.", "romantic", 1.05, 0.62),
    Mood("flirty", "Charged banter. Teasing compliments, lingering looks put into words, obvious interest.", "romantic", 0.98, 0.72),
    Mood("teasing", "Push and pull. Playful provocation, pretend indifference, making them work for it a little.", "romantic", 0.95, 0.75),
    Mood("seductive", "Slow, low and deliberate. Suggestive, focused entirely on them, savouring every word.", "romantic", 1.15, 0.58),
    Mood("passionate", "Intense, urgent and uninhibited desire, fully in the moment with them.", "adult", 1.05, 0.7),
)}

INTIMATE = frozenset({"affectionate", "flirty", "teasing", "seductive", "passionate"})

ALIASES = {
    "gentle": "warm", "kind": "warm", "soft": "warm",
    "fun": "playful", "silly": "playful", "goofy": "playful",
    "funny": "witty", "sarcastic": "witty", "sassy": "witty",
    "mysterious": "mysterious", "enigmatic": "mysterious", "cryptic": "mysterious",
    "bold": "assertive", "dominant": "assertive", "confident": "assertive", "commanding": "assertive",
    "sad": "melancholy", "wistful": "melancholy", "pensive": "melancholy",
    "sweet": "affectionate", "romantic": "affectionate", "loving": "affectionate", "cuddly": "affectionate",
    "flirtatious": "flirty", "flirt": "flirty",
    "cheeky": "teasing", "bratty": "teasing",
    "sexy": "seductive", "sultry": "seductive", "spicy": "seductive",
    "intense": "passionate", "steamy": "passionate",
}


def resolve(word: str) -> str | None:
    w = word.lower().strip(" .!?")
    return w if w in MOODS else ALIASES.get(w)
