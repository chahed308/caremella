from companion import config
from companion.app import Companion
from companion.memory import MemoryStore


class FakeLLM:
    def __init__(self):
        self.calls = []

    def chat(self, messages):
        self.calls.append(messages)
        return "reply"


def make(tmp_path, save=True):
    cfg = config.load(None)
    cfg["memory"]["save_conversations"] = save
    return Companion(FakeLLM(), MemoryStore(tmp_path / "m.db", "pw"), cfg)


def test_remember_and_inject_into_prompt(tmp_path):
    c = make(tmp_path)
    assert "remember" in c.respond("Remember that my favourite colour is teal.")
    c.respond("what colour should I paint my room?")
    system = c.llm.calls[-1][0]["content"]
    assert "my favourite colour is teal" in system
    assert "teal" in c.respond("What do you remember about me?")


def test_history_saved_and_replayed(tmp_path):
    c = make(tmp_path)
    c.respond("hello")
    c.respond("how are you")
    roles = [m["role"] for m in c.llm.calls[-1]]
    assert roles == ["system", "user", "assistant", "user"]


def test_no_history_when_disabled(tmp_path):
    c = make(tmp_path, save=False)
    c.respond("hello")
    c.respond("again")
    assert [m["role"] for m in c.llm.calls[-1]] == ["system", "user"]
    assert c.memory.recent_turns(10) == []


def test_forget_requires_confirmation(tmp_path):
    c = make(tmp_path)
    c.respond("remember I live in Sfax")
    assert "sure" in c.respond("forget everything").lower()
    assert "won't" in c.respond("no")
    assert len(c.memory.facts()) == 1
    c.respond("forget everything")
    c.respond("yes")
    assert c.memory.facts() == []
