"""Microphone capture with simple energy-based end-of-speech detection, and playback."""
from __future__ import annotations

import queue

import numpy as np


def record_utterance(sample_rate: int = 16000, silence_threshold: float = 0.012,
                     silence_seconds: float = 1.0, max_seconds: float = 30,
                     wait_seconds: float = 15) -> np.ndarray | None:
    """Record until the speaker pauses. Returns float32 mono audio, or None if nobody spoke."""
    import sounddevice as sd

    block = int(sample_rate * 0.05)  # 50 ms blocks
    q: queue.Queue[np.ndarray] = queue.Queue()

    def cb(indata, frames, time_info, status):
        q.put(indata[:, 0].copy())

    chunks: list[np.ndarray] = []
    pre_roll: list[np.ndarray] = []
    started = False
    quiet = 0.0
    elapsed = 0.0
    step = block / sample_rate
    with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32", blocksize=block, callback=cb):
        while True:
            data = q.get()
            elapsed += step
            loud = float(np.sqrt(np.mean(data**2))) >= silence_threshold
            if not started:
                pre_roll = (pre_roll + [data])[-6:]  # keep ~300 ms before speech onset
                if loud:
                    started, chunks, elapsed = True, list(pre_roll), 0.0
                elif elapsed >= wait_seconds:
                    return None
                continue
            chunks.append(data)
            quiet = 0.0 if loud else quiet + step
            if quiet >= silence_seconds or elapsed >= max_seconds:
                break
    return np.concatenate(chunks)


def play(samples: np.ndarray, sample_rate: int) -> None:
    import sounddevice as sd

    sd.play(samples, sample_rate)
    sd.wait()
