import os
import stat

import pytest

from companion.memory import MemoryStore, WrongPassphraseError


def test_roundtrip_and_encrypted_on_disk(tmp_path):
    db = tmp_path / "sub" / "mem.db"
    m = MemoryStore(db, "pw")
    m.add_fact("my dog is called Biscuit")
    m.add_turn("user", "secret diary entry")
    m.close()

    raw = db.read_bytes()
    assert b"Biscuit" not in raw and b"diary" not in raw
    assert stat.S_IMODE(os.stat(db).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(db.parent).st_mode) == 0o700

    m = MemoryStore(db, "pw")
    assert [f.text for f in m.facts()] == ["my dog is called Biscuit"]
    assert m.recent_turns(5)[0].text == "secret diary entry"


def test_wrong_passphrase(tmp_path):
    MemoryStore(tmp_path / "m.db", "right").close()
    with pytest.raises(WrongPassphraseError):
        MemoryStore(tmp_path / "m.db", "wrong")


def test_relevant_facts_and_forget(tmp_path):
    m = MemoryStore(tmp_path / "m.db", "pw")
    m.add_fact("I am allergic to peanuts")
    m.add_fact("my sister lives in Tunis")
    m.add_fact("I like jazz")
    assert m.relevant_facts("where does my sister live?", 1)[0].text == "my sister lives in Tunis"
    assert len(m.relevant_facts("hello", 2)) == 2
    m.add_turn("user", "hi")
    m.forget_conversations()
    assert m.recent_turns(5) == [] and len(m.facts()) == 3
    m.forget_all()
    assert m.facts() == []
    m.close()


def test_secrets_and_per_character_turns(tmp_path):
    m = MemoryStore(tmp_path / "m.db", "pw")
    m.set_secret("summary:nova", "they met at a jazz bar")
    m.add_turn("user", "hi nova", "nova")
    m.add_turn("user", "hi sable", "sable")
    assert [t.text for t in m.recent_turns(5, "nova")] == ["hi nova"]
    m.close()
    assert b"jazz" not in (tmp_path / "m.db").read_bytes()
    m = MemoryStore(tmp_path / "m.db", "pw")
    assert m.get_secret("summary:nova") == "they met at a jazz bar"
    m.forget_conversations("nova")
    assert m.recent_turns(5, "nova") == [] and m.get_secret("summary:nova") is None
    assert len(m.recent_turns(5, "sable")) == 1
