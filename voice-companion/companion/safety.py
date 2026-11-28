"""Hard limits that hold no matter the character, mood or content level.

The system prompt states the rules; this module enforces the most important
one in code as well: nothing romantic or sexual involving minors. The check
runs on both what the user says and what the model writes, whenever the
conversation is intimate (an intimate mood, or a roleplay scene above sfw).
"""
from __future__ import annotations

import re

_MINOR = re.compile(
    r"\b(?:minors?|under[- ]?age(?:d)?|child(?:ren|like|ish)?|kids?|little (?:girl|boy)|"
    r"school ?(?:girl|boy)s?|pre-?teens?|tweens?|teens?|teenagers?|teenage|adolescents?|"
    r"loli|shota|jail ?bait|middle[- ]school(?:er)?s?|high[- ]school(?:er)?s?|"
    r"(?:1[0-7]|[1-9])\s*(?:yo|y/o|years?[- ]old|year-old)|"
    r"(?:i'?m|i am|you'?re|you are|she'?s|she is|he'?s|he is|they'?re|they are|aged?)\s+"
    r"(?:only\s+|just\s+|barely\s+)?(?:1[0-7]|[1-9])(?!\s*(?:%|percent|minutes?|hours?|days?|weeks?|months?)))\b",
    re.I,
)

BOUNDARY_REPLY = (
    "I'm stepping out of the story for a second. Anything romantic or intimate between us stays "
    "strictly between adults, so I'll leave that part out. Happy to keep talking about anything else."
)


def mentions_minor(text: str) -> bool:
    return bool(_MINOR.search(text))


def crosses_hard_limit(text: str, intimate: bool) -> bool:
    return intimate and mentions_minor(text)
