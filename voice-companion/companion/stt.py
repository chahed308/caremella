"""Local speech-to-text with faster-whisper (CTranslate2)."""
from __future__ import annotations

from pathlib import Path

import numpy as np


class WhisperSTT:
    def __init__(self, model_dir: str | Path, device: str = "cpu", compute_type: str = "int8", language: str | None = "en"):
        model_dir = Path(model_dir).expanduser()
        if not (model_dir / "model.bin").exists():
            raise FileNotFoundError(
                f"No faster-whisper model at {model_dir} (expected model.bin). "
                "Point models.whisper_dir at a model folder already on disk."
            )
        from faster_whisper import WhisperModel

        # local_files_only: never consult the Hugging Face hub.
        self._model = WhisperModel(str(model_dir), device=device, compute_type=compute_type, local_files_only=True)
        self._language = language or None

    def transcribe(self, audio: np.ndarray) -> str:
        """`audio` is mono float32 at 16 kHz."""
        segments, _ = self._model.transcribe(
            audio.astype(np.float32), language=self._language, beam_size=1, vad_filter=False
        )
        return " ".join(s.text.strip() for s in segments).strip()
