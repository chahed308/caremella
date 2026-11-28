from __future__ import annotations

import copy
import tomllib
from pathlib import Path

DEFAULT_CONFIG_PATH = Path("~/.config/caremella-companion/config.toml").expanduser()

DEFAULTS: dict = {
    "models": {
        "whisper_dir": "",
        "llm_path": "",
        "piper_model": "",
        "piper_bin": "piper",
    },
    "llm": {
        "n_ctx": 8192, "n_threads": 0, "n_gpu_layers": 0, "chat_format": "",
        "max_tokens": 300, "temperature": 0.85, "top_p": 0.95, "min_p": 0.05,
        "repeat_penalty": 1.1, "presence_penalty": 0.3, "frequency_penalty": 0.3,
    },
    "stt": {"device": "cpu", "compute_type": "int8", "language": "en"},
    "audio": {"sample_rate": 16000, "silence_threshold": 0.012, "silence_seconds": 1.0, "max_seconds": 30},
    "memory": {
        "path": "~/.local/share/caremella-companion/memory.db",
        "save_conversations": True,
        "recent_turns": 16,
        "max_facts_in_prompt": 6,
        "summarize_every": 20,
    },
    "user": {
        "name": "you",
        "adult_confirmed": False,   # must be true (you are 18+) to unlock the "adult" level
    },
    "companion": {
        "character": "nova",
        "characters_dir": "~/.config/caremella-companion/characters",
        "content_level": "romantic",  # sfw | romantic | adult
        "safeword": "red",
        "speak_actions": False,
    },
}


def load(path: str | Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    p = Path(path).expanduser() if path else DEFAULT_CONFIG_PATH
    if p.exists():
        with p.open("rb") as f:
            user = tomllib.load(f)
        for section, values in user.items():
            cfg.setdefault(section, {}).update(values)
    elif path:
        raise FileNotFoundError(f"Config file not found: {p}")
    return cfg


def expand(p: str) -> Path:
    return Path(p).expanduser()
