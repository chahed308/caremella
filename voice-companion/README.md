# Caremella voice companion: local only

A voice companion that runs entirely on your computer. You talk, it listens,
thinks and answers out loud. **No cloud services, API keys or network calls.**

| Stage          | Engine                                   | Runs as |
|----------------|------------------------------------------|---------|
| Speech → text  | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper on CTranslate2) | in-process |
| Language model | [llama.cpp](https://github.com/ggerganov/llama.cpp) via `llama-cpp-python`, any GGUF chat model | in-process |
| Text → speech  | [Piper](https://github.com/rhasspy/piper) ONNX voices | child process over stdin/stdout pipes |
| Memory         | SQLite, encrypted with a key from your passphrase (scrypt + Fernet) | local file |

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
  keep only facts you ask it to remember. Say *"forget our conversations"* or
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
python -m companion             # speak and listen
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

## Tests

```bash
pip install pytest && python -m pytest
```

The tests cover encryption at rest, file permissions, wrong-passphrase
rejection, the network guard and the conversation and memory logic. They use a
stand-in LLM, so you don't need any models.
