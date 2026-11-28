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
    "llm": {"n_ctx": 4096, "n_threads": 0, "n_gpu_layers": 0, "max_tokens": 256, "temperature": 0.7},
    "stt": {"device": "cpu", "compute_type": "int8", "language": "en"},
    "audio": {"sample_rate": 16000, "silence_threshold": 0.012, "silence_seconds": 1.0, "max_seconds": 30},
    "memory": {
        "path": "~/.local/share/caremella-companion/memory.db",
        "save_conversations": True,
        "recent_turns": 8,
        "max_facts_in_prompt": 6,
    },
    "persona": {
        "name": "Mella",
        "system_prompt": (
            "You are Mella, a warm, concise voice companion running entirely on the user's "
            "own computer. Keep replies short and conversational (one to three sentences) "
            "because they will be spoken aloud."
        ),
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
