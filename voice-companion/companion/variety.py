"""Keeps the character from sounding repetitive or like a generic assistant."""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z']+")

ASSISTANT_PHRASES = (
    "as an ai", "as a language model", "i'm just an ai", "i am an ai language model",
    "how can i assist", "how can i help you", "i'm here to help", "i am here to help",
    "is there anything else", "let me know if you", "feel free to", "i hope this helps",
    "great question", "i understand your", "it sounds like you",
)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def opener(text: str, n: int = 3) -> str:
    return " ".join(_words(text)[:n])


def _trigrams(text: str) -> set[tuple[str, ...]]:
    w = _words(text)
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


def similarity(a: str, b: str) -> float:
    ta, tb = _trigrams(a), _trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def assistant_like(text: str) -> bool:
    low = text.lower()
    return any(p in low for p in ASSISTANT_PHRASES)


def problems(reply: str, recent: list[str]) -> list[str]:
    """Reasons this draft should be rewritten (empty list = fine)."""
    found = []
    op = opener(reply)
    if op and len(_words(reply)) > 3 and any(opener(r) == op for r in recent[-3:]):
        found.append(f'it starts with "{op}" again')
    if any(similarity(reply, r) > 0.45 for r in recent[-6:]):
        found.append("it repeats an earlier reply")
    if assistant_like(reply):
        found.append("it sounds like a customer-service assistant, not you")
    return found


def recent_openers(recent: list[str], k: int = 4) -> list[str]:
    seen = []
    for r in reversed(recent):
        op = opener(r)
        if op and op not in seen:
            seen.append(op)
        if len(seen) >= k:
            break
    return seen
