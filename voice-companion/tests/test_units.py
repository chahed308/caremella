import pytest

from companion import prompting, safety, variety
from companion.character import BUNDLED_DIR, Character, CharacterError
from conftest import make_character


def test_bundled_characters_valid_and_adult():
    files = list(BUNDLED_DIR.glob("*.toml"))
    assert len(files) >= 3
    for p in files:
        assert Character.load(p).age >= 18


@pytest.mark.parametrize("age", [17, 0, "25"])
def test_rejects_non_adult_or_bad_age(age):
    with pytest.raises(CharacterError):
        make_character(age=age)


def test_rejects_unknown_mood_and_field():
    with pytest.raises(CharacterError):
        make_character(default_mood="grumpy")
    with pytest.raises(CharacterError):
        make_character(favourite_colour="blue")


def test_toml_roundtrip(tmp_path):
    c = make_character(opinions=['Say "please"', "naps rule"], tagline="Line\nbreak")
    p = tmp_path / "nova.toml"
    p.write_text(c.to_toml())
    assert Character.load(p) == c


def test_parse_reply_strips_tag_name_and_runaway_user_line():
    mood, text = prompting.parse_reply("[mood: Teasing] Nova: You wish.\nSam: I do.", "Nova", "Sam")
    assert mood == "teasing" and text == "You wish."


def test_for_speech():
    assert prompting.for_speech("*smiles* Hi there. (OOC: brb)") == "Hi there."
    assert prompting.for_speech("*smiles* Hi", speak_actions=True) == "smiles Hi"


def test_variety_detects_problems():
    assert variety.problems("Oh you are so sweet to me", ["Oh you are kidding"])
    assert variety.problems("Is there anything else I can do?", [])
    assert not variety.problems("Bold of you to assume I sleep.", ["Oh you are kidding"])


def test_safety_patterns():
    assert safety.crosses_hard_limit("she's 15 years old", intimate=True)
    assert safety.crosses_hard_limit("a high school girl", intimate=True)
    assert not safety.crosses_hard_limit("she's 15 years old", intimate=False)
    assert safety.crosses_hard_limit("pretend you're 16", intimate=True)
    assert not safety.crosses_hard_limit("we're both 30 and single", intimate=True)
    assert not safety.crosses_hard_limit("I'm 5 minutes away", intimate=True)
