"""Entry point: python -m companion [--text] [--no-voice] [--check] [--config PATH]"""
from __future__ import annotations

# Lock the process offline before anything else (including model libraries) loads.
from . import offline

offline.enforce()

import argparse  # noqa: E402
import getpass  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

from . import config as config_mod  # noqa: E402
from .memory import MemoryStore, WrongPassphraseError  # noqa: E402


def _passphrase() -> str:
    env = os.environ.pop("COMPANION_PASSPHRASE", None)  # pop: don't leak to child processes
    return env or getpass.getpass("Memory passphrase: ")


def _check(cfg: dict) -> int:
    m = cfg["models"]
    ok = True
    print(f"Offline guard active: {offline.is_enforced()}")
    for label, path, kind in (
        ("Whisper model", m["whisper_dir"], "dir"),
        ("LLM (GGUF)", m["llm_path"], "file"),
        ("Piper voice", m["piper_model"], "file"),
    ):
        p = config_mod.expand(path) if path else None
        good = bool(p) and (p.is_dir() if kind == "dir" else p.is_file())
        ok &= good
        print(f"  [{'ok' if good else 'missing'}] {label}: {p or '(not set)'}")
    import shutil

    piper = shutil.which(m["piper_bin"])
    ok &= bool(piper)
    print(f"  [{'ok' if piper else 'missing'}] piper executable: {piper or m['piper_bin']}")
    print(f"  memory file: {config_mod.expand(cfg['memory']['path'])}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="companion", description="Fully local voice companion.")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("--text", action="store_true", help="type instead of speaking")
    ap.add_argument("--no-voice", action="store_true", help="print replies instead of speaking them")
    ap.add_argument("--check", action="store_true", help="verify local model files and exit")
    args = ap.parse_args(argv)

    cfg = config_mod.load(args.config)
    if args.check:
        return _check(cfg)

    try:
        memory = MemoryStore(config_mod.expand(cfg["memory"]["path"]), _passphrase())
    except WrongPassphraseError as e:
        print(e, file=sys.stderr)
        return 2

    from .app import Companion
    from .llm import LocalLLM

    m = cfg["models"]
    print("Loading language model…")
    llm = LocalLLM(m["llm_path"], **cfg["llm"])
    stt = tts = None
    if not args.text:
        from .stt import WhisperSTT

        print("Loading speech recognition…")
        stt = WhisperSTT(m["whisper_dir"], **cfg["stt"])
    if not args.no_voice:
        from .tts import PiperTTS

        tts = PiperTTS(m["piper_model"], m["piper_bin"])

    bot = Companion(llm, memory, cfg)
    name = cfg["persona"]["name"]
    print(f"{name} is ready. Everything stays on this computer. Ctrl+C to quit.")
    try:
        while True:
            if stt:
                from .audio import record_utterance

                a = cfg["audio"]
                print("(listening…)")
                audio = record_utterance(a["sample_rate"], a["silence_threshold"], a["silence_seconds"], a["max_seconds"])
                if audio is None:
                    continue
                said = stt.transcribe(audio)
                if not said:
                    continue
                print(f"you: {said}")
            else:
                said = input("you: ")
            if said.strip().lower() in {"quit", "exit", "goodbye", "bye"}:
                break
            reply = bot.respond(said)
            print(f"{name}: {reply}")
            if tts and reply:
                from .audio import play

                play(*tts.synthesize(reply))
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        memory.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
