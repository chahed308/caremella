"""Local text-to-speech with Piper.

Runs the `piper` executable as a child process and exchanges text/audio over
stdin/stdout pipes, so no port or socket is ever opened.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np


class PiperTTS:
    def __init__(self, model_path: str | Path, piper_bin: str = "piper"):
        self.model_path = Path(model_path).expanduser()
        cfg_path = self.model_path.with_name(self.model_path.name + ".json")
        if not self.model_path.exists() or not cfg_path.exists():
            raise FileNotFoundError(
                f"Piper voice missing: need both {self.model_path} and {cfg_path} on disk."
            )
        self.sample_rate = int(json.loads(cfg_path.read_text())["audio"]["sample_rate"])
        resolved = shutil.which(str(Path(piper_bin).expanduser()))
        if not resolved:
            raise FileNotFoundError(f"Piper executable not found: {piper_bin}")
        self._bin = resolved

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Return (int16 mono samples, sample_rate)."""
        proc = subprocess.run(
            [self._bin, "--model", str(self.model_path), "--output_raw"],
            input=text.replace("\n", " ").encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"piper failed: {proc.stderr.decode(errors='replace').strip()}")
        return np.frombuffer(proc.stdout, dtype=np.int16), self.sample_rate
