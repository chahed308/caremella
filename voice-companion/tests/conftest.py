import copy

import pytest

from companion import config
from companion.app import Companion
from companion.character import Character
from companion.memory import MemoryStore


class FakeLLM:
    """Returns scripted replies (cycling the last one) and records every call."""

    def __init__(self, replies=None):
        self.replies = list(replies or ["[mood: playful] Well hello there."])
        self.calls = []

    def chat(self, messages, stop=None, **kw):
        self.calls.append({"messages": messages, "stop": stop, **kw})
        if len(self.replies) > 1:
            return self.replies.pop(0)
        return self.replies[0]

    @property
    def last_system(self):
        return self.calls[-1]["messages"][0]["content"]


def make_character(**kw):
    base = dict(name="Nova", age=29, personality=["witty"], default_mood="playful", max_content_level="adult")
    base.update(kw)
    return Character.from_dict(base)


@pytest.fixture
def make(tmp_path):
    def _make(replies=None, level="romantic", adult=False, save=True, character=None, chars=None):
        cfg = copy.deepcopy(config.DEFAULTS)
        cfg["companion"]["content_level"] = level
        cfg["companion"]["characters_dir"] = str(tmp_path / "chars")
        cfg["user"].update(name="Sam", adult_confirmed=adult)
        cfg["memory"]["save_conversations"] = save
        chars = chars or {}
        loader = lambda n: chars[n.lower()] if n.lower() in chars else make_character(name=n.title())
        return Companion(FakeLLM(replies), MemoryStore(tmp_path / "m.db", "pw"), cfg,
                         character or make_character(), load_character=loader)
    return _make
