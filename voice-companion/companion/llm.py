"""Local language model via llama.cpp (llama-cpp-python), loaded in-process."""
from __future__ import annotations

from pathlib import Path


class LocalLLM:
    def __init__(self, model_path: str | Path, n_ctx: int = 4096, n_threads: int = 0,
                 n_gpu_layers: int = 0, max_tokens: int = 256, temperature: float = 0.7):
        model_path = Path(model_path).expanduser()
        if not model_path.is_file():
            raise FileNotFoundError(f"No GGUF model at {model_path}. Point models.llm_path at a local file.")
        from llama_cpp import Llama

        self._llm = Llama(
            model_path=str(model_path),
            n_ctx=n_ctx,
            n_threads=n_threads or None,
            n_gpu_layers=n_gpu_layers,
            verbose=False,
        )
        self.max_tokens = max_tokens
        self.temperature = temperature

    def chat(self, messages: list[dict]) -> str:
        out = self._llm.create_chat_completion(
            messages=messages, max_tokens=self.max_tokens, temperature=self.temperature
        )
        return out["choices"][0]["message"]["content"].strip()
