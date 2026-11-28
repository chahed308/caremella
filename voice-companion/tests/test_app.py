def test_remember_and_inject_into_prompt(make):
    c = make()
    assert "remember" in c.respond("Remember that my favourite colour is teal.").text
    c.respond("what colour should I paint my room?")
    assert "my favourite colour is teal" in c.llm.last_system
    assert "teal" in c.respond("What do you remember about me?").text


def test_history_saved_replayed_and_per_character(make):
    c = make(["[mood: playful] One.", "[mood: witty] Two, obviously.", "[mood: warm] Hi, I'm new here."])
    c.respond("hello")
    c.respond("how are you")
    roles = [m["role"] for m in c.llm.calls[-1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    c.respond("/character sable")
    # Sable's prompt must not contain Nova's history: system + the greeting cue only.
    assert [m["role"] for m in c.llm.calls[-1]["messages"]] == ["system", "user"]
    assert c.character.name == "Sable"


def test_context_kept_in_session_when_not_saved(make):
    c = make(["[mood: playful] A.", "[mood: playful] B is different."], save=False)
    c.respond("hello")
    c.respond("again")
    assert [m["role"] for m in c.llm.calls[-1]["messages"]] == ["system", "user", "assistant", "user"]
    assert c.memory.recent_turns(10, "nova") == []


def test_model_mood_tag_sets_mood_and_is_hidden(make):
    c = make(["[mood: flirty] Oh, you noticed?"])
    r = c.respond("you look nice tonight")
    assert r.mood == "flirty" and r.text == "Oh, you noticed?"
    assert c.memory.get_secret("mood:nova") == "flirty"


def test_mood_tag_beyond_level_is_ignored(make):
    c = make(["[mood: passionate] Come here."], level="romantic")
    assert c.respond("hey").mood == "playful"


def test_requested_mood_and_aliases(make):
    c = make(["[mood: warm] Mm, alright."])
    r = c.respond("be more flirtatious")
    assert c.mood == "flirty" and r.mood == "flirty"  # model's tag doesn't override an explicit request
    assert "Can't switch" in c.respond("/mood passionate").text  # needs adult


def test_adult_level_requires_confirmation(make):
    c = make(level="adult", adult=False)
    assert c.level == "romantic"
    assert "locked" in c.respond("/level adult").text
    c2 = make(level="adult", adult=True)
    assert c2.level == "adult" and "passionate" in c2.allowed_moods
    assert "explicit sexual content between consenting adult" in (c2.respond("hi") and c2.llm.last_system)


def test_character_ceiling_caps_level(make):
    from conftest import make_character
    c = make(level="adult", adult=True, character=make_character(max_content_level="sfw"))
    assert c.level == "sfw"
    assert all(m not in c.allowed_moods for m in ("flirty", "seductive", "passionate"))


def test_scene_ooc_and_safeword(make):
    c = make(["[mood: mysterious] *leans on the bar* You're late."])
    c.respond("/scene a jazz bar at midnight, we're strangers")
    assert c.scene and "jazz bar" in c.llm.last_system and "asterisks" in c.llm.last_system
    c.respond("/ooc this is fun")
    assert c.llm.calls[-1]["messages"][-1]["content"] == "(OOC: this is fun)"
    r = c.respond("Red")
    assert c.scene is None and not r.in_character and "okay" in r.text.lower()
    assert c.mood == "warm"


def test_hard_limit_on_user_input_when_intimate(make):
    c = make(["[mood: flirty] Hey you."])
    c.respond("/mood flirty")
    n = len(c.llm.calls)
    r = c.respond("pretend you're 16")
    assert not r.in_character and "adults" in r.text and len(c.llm.calls) == n  # model never called
    assert c.mood == "warm"


def test_minor_mentions_fine_outside_intimate_context(make):
    c = make(["[mood: warm] Aw, is she feeling better?"])
    assert c.respond("my kid was sick today").in_character


def test_hard_limit_on_model_output(make):
    c = make(["[mood: flirty] Mm, hello.", "[mood: flirty] Let's pretend I'm a schoolgirl"])
    c.respond("/mood flirty")
    r = c.respond("tell me a fantasy")
    assert not r.in_character and "adults" in r.text


def test_repetition_triggers_rewrite(make):
    c = make(["[mood: playful] Oh you are trouble tonight.", "[mood: playful] Oh you are trouble tonight.",
              "[mood: witty] Fine. I'll allow it, just this once."])
    c.respond("hi")
    r = c.respond("hi again")
    assert r.text == "Fine. I'll allow it, just this once."
    assert "rejected" in c.llm.last_system and c.llm.calls[-1]["temperature"] > 0.85


def test_assistant_phrasing_triggers_rewrite(make):
    c = make(["[mood: warm] How can I assist you today?", "[mood: playful] Took you long enough."])
    assert c.respond("hey").text == "Took you long enough."


def test_running_summary(make):
    c = make(["[mood: playful] Sure thing number one."])
    c.cfg["memory"].update(recent_turns=4, summarize_every=4)
    replies = [f"[mood: playful] Reply {w} about something entirely unrelated {w}." for w in
               "alpha bravo charlie delta echo foxtrot golf hotel".split()]
    c.llm.replies = replies + ["They talked about the Greek alphabet and laughed a lot."]
    for i in range(5):
        c.respond(f"message number {i} " + "xyz" * i)
    assert c.memory.get_secret("summary:nova")
    c.respond("next")
    systems = [call["messages"][0]["content"] for call in c.llm.calls]
    assert any("What has happened between you and Sam" in s for s in systems)


def test_forget_requires_confirmation(make):
    c = make()
    c.respond("remember I live in Sfax")
    assert "sure" in c.respond("forget everything").text.lower()
    assert "won't" in c.respond("no").text
    assert len(c.memory.facts()) == 1
    c.respond("forget everything")
    c.respond("yes")
    assert c.memory.facts() == []
