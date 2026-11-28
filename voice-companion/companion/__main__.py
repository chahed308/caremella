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


def _new_character(cfg: dict) -> int:
    """Interactive wizard that writes a character sheet to your characters folder."""
    from .character import Character, CharacterError
    from .moods import LEVELS, MOODS

    def ask(q, default=""):
        a = input(f"{q}" + (f" [{default}]" if default else "") + ": ").strip()
        return a or default

    def ask_list(q):
        a = input(f"{q} (separate with ;): ").strip()
        return [x.strip() for x in a.split(";") if x.strip()]

    print("Create a character. Press Enter to skip optional fields.")
    try:
        age = int(ask("Age (18 or older)"))
    except ValueError:
        print("Age must be a number.")
        return 1
    data = dict(
        name=ask("Name"),
        age=age,
        pronouns=ask("Pronouns", "she/her"),
        tagline=ask("Describe them in one line"),
        appearance=ask("Appearance"),
        backstory=ask("Backstory"),
        personality=ask_list("Personality traits, e.g. witty; confident; mysterious"),
        speaking_style=ask("How do they talk?"),
        humour=ask("Their sense of humour"),
        opinions=ask_list("A few strong opinions"),
        likes=ask_list("Likes"),
        dislikes=ask_list("Dislikes"),
        relationship=ask("Their relationship with you"),
        example_lines=ask_list("A few lines in their voice"),
        default_mood=ask(f"Default mood ({', '.join(MOODS)})", "warm"),
        max_content_level=ask(f"Highest content level ({' | '.join(LEVELS)})", "adult"),
    )
    try:
        ch = Character.from_dict(data)
    except (CharacterError, TypeError) as e:
        print(f"Not saved: {e}")
        return 1
    out_dir = config_mod.expand(cfg["companion"]["characters_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ch.key.replace(' ', '_')}.toml"
    if path.exists() and ask(f"{path} exists. Overwrite? (y/n)", "n").lower() != "y":
        return 1
    path.write_text(ch.to_toml(), encoding="utf-8")
    print(f"Saved {path}. Edit it any time; start with: python -m companion --character {ch.key}")
    return 0


class _Voices:
    """Picks the Piper voice and mood-dependent delivery for the current character."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._cache: dict[str, object] = {}

    def speak(self, bot, reply) -> None:
        from . import prompting
        from .audio import play
        from .moods import MOODS
        from .tts import PiperTTS

        text = prompting.for_speech(reply.text, self.cfg["companion"]["speak_actions"])
        if not text:
            return
        v = bot.character.voice
        model = v.piper_model or self.cfg["models"]["piper_model"]
        if model not in self._cache:
            self._cache[model] = PiperTTS(model, self.cfg["models"]["piper_bin"])
        mood = MOODS[reply.mood]
        play(*self._cache[model].synthesize(
            text, length_scale=mood.length_scale * v.length_scale,
            noise_scale=mood.noise_scale * v.noise_scale, speaker=v.speaker))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="companion", description="Fully local voice companion.")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("--character", help="character to talk to (overrides config)")
    ap.add_argument("--text", action="store_true", help="type instead of speaking")
    ap.add_argument("--no-voice", action="store_true", help="print replies instead of speaking them")
    ap.add_argument("--check", action="store_true", help="verify local model files and exit")
    ap.add_argument("--list-characters", action="store_true", help="list available characters and exit")
    ap.add_argument("--new-character", action="store_true", help="create a character interactively")
    args = ap.parse_args(argv)

    cfg = config_mod.load(args.config)
    from . import character as character_mod

    if args.check:
        return _check(cfg)
    if args.new_character:
        return _new_character(cfg)
    if args.list_characters:
        for name, path in sorted(character_mod.available(cfg["companion"]["characters_dir"]).items()):
            print(f"{name:12} {path}")
        return 0

    try:
        ch = character_mod.find(args.character or cfg["companion"]["character"], cfg["companion"]["characters_dir"])
    except character_mod.CharacterError as e:
        print(e, file=sys.stderr)
        return 2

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
    stt = None
    if not args.text:
        from .stt import WhisperSTT

        print("Loading speech recognition…")
        stt = WhisperSTT(m["whisper_dir"], **cfg["stt"])
    voices = None if args.no_voice else _Voices(cfg)

    bot = Companion(llm, memory, cfg, ch)
    print(f"{ch.name} is here (mood: {bot.mood}, content: {bot.level}). Everything stays on this computer.")
    print(f"Safeword: \"{bot.safeword}\". Type /help for commands. Ctrl+C to quit.")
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
                print(f"{cfg['user']['name']}: {said}")
            else:
                said = input(f"{cfg['user']['name']}: ")
            if said.strip().lower() in {"quit", "exit", "/quit"}:
                break
            reply = bot.respond(said)
            if not reply.text:
                continue
            label = bot.character.name if reply.in_character else "·"
            print(f"{label} [{reply.mood}]: {reply.text}" if reply.in_character else f"{label} {reply.text}")
            if voices:
                voices.speak(bot, reply)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        memory.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
