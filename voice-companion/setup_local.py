"""One-time setup: downloads the three local models and writes config.toml.

This is the ONLY part of the project that uses the internet. Run it once:
    python setup_local.py            # language model only (typed chat)
    python setup_local.py --voice    # also speech recognition + a voice
After this, the companion runs fully offline.
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"

LLM = ("bartowski/Llama-3.2-3B-Instruct-GGUF", "Llama-3.2-3B-Instruct-Q4_K_M.gguf")
WHISPER = "Systran/faster-whisper-small.en"
PIPER = ("rhasspy/piper-voices", "en/en_US/amy/medium/en_US-amy-medium.onnx")


def set_key(text: str, key: str, value: str) -> str:
    return re.sub(rf"(?m)^{key}\s*=.*$", f'{key} = "{value}"', text, count=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", action="store_true", help="also download speech recognition and a voice")
    ap.add_argument("--name", default="", help="what the companion should call you")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download, snapshot_download

    MODELS.mkdir(exist_ok=True)
    print("Downloading the language model (~2 GB)…")
    llm = hf_hub_download(LLM[0], LLM[1], local_dir=MODELS)

    cfg_path = HERE / "config.toml"
    if not cfg_path.exists():
        shutil.copy(HERE / "config.example.toml", cfg_path)
    cfg = cfg_path.read_text(encoding="utf-8")
    cfg = set_key(cfg, "llm_path", Path(llm).as_posix())
    cfg = set_key(cfg, "path", (HERE / "memory" / "memory.db").as_posix())

    if args.voice:
        print("Downloading speech recognition (~500 MB)…")
        whisper = snapshot_download(WHISPER, local_dir=MODELS / "whisper")
        print("Downloading a voice (~60 MB)…")
        onnx = hf_hub_download(PIPER[0], PIPER[1], local_dir=MODELS / "piper")
        hf_hub_download(PIPER[0], PIPER[1] + ".json", local_dir=MODELS / "piper")
        cfg = set_key(cfg, "whisper_dir", Path(whisper).as_posix())
        cfg = set_key(cfg, "piper_model", Path(onnx).as_posix())
        piper = shutil.which("piper")
        if piper:
            cfg = set_key(cfg, "piper_bin", Path(piper).as_posix())

    if args.name:
        cfg = set_key(cfg, "name", args.name)
    cfg_path.write_text(cfg, encoding="utf-8")
    print(f"\nDone. Config written to {cfg_path}")
    print("Start chatting:  python -m companion --config config.toml --text --no-voice")
    if args.voice:
        print("Or talk to it:   python -m companion --config config.toml")


if __name__ == "__main__":
    main()
