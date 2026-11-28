# Caremella voice companion: local only

A customisable AI companion you talk to out loud. It plays a consistent
fictional character with a personality, opinions, humour and changing moods.
It can be friendly, romantic, or (if you opt in) adult. It runs entirely on
your computer. **No cloud services, API keys or network calls.**

| Stage          | Engine                                   | Runs as |
|----------------|------------------------------------------|---------|
| Speech → text  | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper on CTranslate2) | in-process |
| Language model | [llama.cpp](https://github.com/ggerganov/llama.cpp) via `llama-cpp-python`, any GGUF chat model | in-process |
| Text → speech  | [Piper](https://github.com/rhasspy/piper) ONNX voices | child process over stdin/stdout pipes |
| Memory         | SQLite, encrypted with a key from your passphrase (scrypt + Fernet) | local file |

## Quick start (one command)

You need Python 3.11+ and Git. Then:

```bash
git clone -b claude/sleepy-archimedes-y9jm34 https://github.com/chahed308/caremella.git
cd caremella/voice-companion
./setup.sh --voice --name YourName          # Mac / Linux
.\setup.ps1 -Voice -Name YourName           # Windows PowerShell
```

This downloads the models (about 2.5 GB, the only time anything goes online)
and writes `config.toml`. Then:

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m companion --config config.toml --text --no-voice   # type
python -m companion --config config.toml                     # talk
```

Leave out `--voice` / `-Voice` for typed chat only (a smaller download).

## Privacy guarantees

* **Network locked off.** On start-up `companion/offline.py` sets the
  Hugging Face offline and no-telemetry flags, then replaces socket
  `connect`, `sendto`, `create_connection` and DNS lookup so that any attempt
  to reach a network, localhost included, raises `NetworkBlockedError`.
  There is no server or port. Only Unix-domain sockets, which can't leave the
  machine, are allowed.
* **No downloads.** Every model is loaded from a path you give.
  faster-whisper runs with `local_files_only=True`.
* **Encrypted memory.** Messages and remembered facts are encrypted before
  they reach disk. The passphrase and key are never stored. The database
  folder is `0700` and the file `0600`. SQLite `secure_delete` overwrites
  erased data. Ids, timestamps and the speaker role are the only plaintext.
* **You control what is kept.** Set `memory.save_conversations = false` to
  keep only facts you ask it to remember; context then lasts only for the
  session. Say *"forget our conversations"* or
  *"forget everything"*, then *"yes"*, to erase them.

## Setup (one-time)

You get the models yourself, once, before the first run. After that the
machine can stay offline for good.

```bash
cd voice-companion
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Put these on disk, for example in `~/models`:

1. **Whisper**: a CTranslate2 model folder that contains `model.bin`, e.g.
   `Systran/faster-whisper-small.en`.
2. **LLM**: a chat-tuned `.gguf` file. A 3B–8B model at Q4_K_M fits most
   laptops, e.g. Llama 3.2 3B Instruct or Qwen2.5 7B Instruct.
3. **Piper voice**: an `.onnx` file plus the `.onnx.json` that goes with it,
   e.g. `en_US-amy-medium`.

```bash
mkdir -p ~/.config/caremella-companion
cp config.example.toml ~/.config/caremella-companion/config.toml   # edit the paths
python -m companion --check     # confirms every file is present
```

## Use

```bash
python -m companion             # speak and listen (uses [companion].character)
python -m companion --character sable
python -m companion --list-characters
python -m companion --text      # type, still hear replies
python -m companion --text --no-voice   # pure text, handy for testing
```

You enter the memory passphrase at start-up. For scripts you can set
`COMPANION_PASSPHRASE` instead; it is removed from the environment right after
it is read. Voice commands:

* "Remember that …" saves a fact. Facts are added to the prompt when they
  relate to what you say.
* "What do you remember about me?"
* "Forget our conversations" / "Forget everything" (asks you to confirm)
* "Goodbye" quits.

## Characters

A character is a TOML sheet: name, **age (must be 18+, enforced)**, pronouns,
appearance, backstory, personality traits, speaking style, humour, opinions,
likes and dislikes, relationship to you, example lines, default mood, the
moods they can use, the highest content level they allow, and voice settings
(their own Piper voice, speaker, pace).

Three come bundled in `characters/`:

| Character | Default mood | In short |
|-----------|--------------|----------|
| **Nova** (she/her, 29)  | playful    | witty sound engineer who flirts like it's a competitive sport |
| **Sable** (they/them, 34) | mysterious | night-shift bookseller who answers questions with better questions |
| **Dante** (he/him, 32)  | assertive  | chef, direct and protective, with strong opinions about carbonara |

To make your own, run `python -m companion --new-character`, or copy a
bundled file into `~/.config/caremella-companion/characters/` and edit it.
A file there with the same name replaces the bundled one. Each character keeps
its own conversation history, mood and running summary.

### What makes it feel like a character, not an assistant

* A detailed character prompt plus style rules: react before answering, hold
  opinions, disagree, vary reply length, no help menus or "anything else?",
  no therapy-speak.
* **Anti-repetition.** Each draft is checked against recent replies (repeated
  openings, overlapping phrasing) and against assistant phrases ("How can I
  assist…"). A draft that fails is rewritten with a nudge at a higher
  temperature. The prompt also lists recent openings to avoid, and the
  sampling settings penalise repetition.
* **Long-term context.** The last 16 turns are replayed word for word. Older
  turns are folded into an encrypted running summary of the relationship, so
  shared jokes and story threads carry over between sessions.

### Moods

`warm` `playful` `witty` `mysterious` `assertive` `melancholy` (any level) ·
`affectionate` `flirty` `teasing` `seductive` (romantic+) · `passionate`
(adult)

The model picks its mood each turn with a hidden tag, so the mood shifts with
the conversation. You can ask for one ("be more cheeky", "/mood seductive").
Mood also changes the voice: seductive and mysterious are slower and lower,
playful is quicker and more animated.

### Content levels

| Level | What's allowed |
|-------|----------------|
| `sfw`      | friendly conversation; flirting is deflected with humour |
| `romantic` (default) | flirting, teasing, affection, seduction, kissing; sexual content fades to black |
| `adult`    | explicit content between consenting adult characters, paced by you |

`adult` stays locked unless you set `adult_confirmed = true` under `[user]`,
which confirms you are 18 or older. A character's `max_content_level` can
lower the level for that character. Change level mid-session with
`/level romantic`.

Many instruct models are tuned to decline romantic roleplay. If yours keeps
breaking character, try a GGUF model made for creative writing or roleplay
whose licence you're happy with.

### Roleplay scenes

* `/scene a rooftop bar at midnight, we've just met` (or "let's roleplay: …")
  starts a scene. The character narrates their own actions in `*asterisks*`
  and never decides what you do or feel. Actions aren't read aloud unless
  `speak_actions = true`.
* `/ooc …` steps outside the story. `/endscene` (or "end the scene") goes back
  to normal talk.
* **Safeword** (default `red`, or `/stop`): ends the scene immediately, resets
  the mood to warm and checks in on you. This is handled in code, so it works
  whatever the model does.

### Rules that always apply

These are enforced in code as well as in the prompt, whatever the character,
mood or level:

* **Adults only.** Characters under 18 can't be loaded. During intimate moods
  or scenes, any mention of minors, from you or from the model, stops the
  romance and steps out of character. The model is never asked to continue.
* **Consent** is clear and enthusiastic in the fiction. No coercion or
  non-consent, and no sexual content about real people.
* The character answers honestly if you sincerely ask whether it's an AI. It
  drops the fiction if you seem genuinely distressed.

### All commands

`/help` `/mood NAME` `/moods` `/level LEVEL` `/character NAME` ("switch to
Sable") `/characters` `/scene SETUP` `/endscene` `/ooc TEXT` `/stop`, plus
"remember that …", "what do you remember about me?", "forget our
conversations" and "forget everything". `quit` exits.

## Tests

```bash
pip install pytest && python -m pytest
```

The tests cover encryption at rest, file permissions, wrong-passphrase
rejection, the network guard, character validation, moods, content levels and
their locks, scenes and the safeword, the adults-only checks,
anti-repetition, running summaries and per-character memory. They use a
stand-in LLM, so you don't need any models.
