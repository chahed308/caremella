"""Local language model via llama.cpp (llama-cpp-python), loaded in-process."""
from __future__ import annotations

from pathlib import Path

SAMPLING_KEYS = ("max_tokens", "temperature", "top_p", "min_p", "top_k",
                 "repeat_penalty", "presence_penalty", "frequency_penalty")


class LocalLLM:
    def __init__(self, model_path: str | Path, n_ctx: int = 8192, n_threads: int = 0,
                 n_gpu_layers: int = 0, chat_format: str = "", **sampling):
        model_path = Path(model_path).expanduser()
        if not model_path.is_file():
            raise FileNotFoundError(f"No GGUF model at {model_path}. Point models.llm_path at a local file.")
        unknown = set(sampling) - set(SAMPLING_KEYS)
        if unknown:
            raise ValueError(f"unknown [llm] settings: {sorted(unknown)}")
        from llama_cpp import Llama

        self._llm = Llama(
            model_path=str(model_path),
            n_ctx=n_ctx,
            n_threads=n_threads or None,
            n_gpu_layers=n_gpu_layers,
            chat_format=chat_format or None,  # None = use the template stored in the GGUF
            verbose=False,
        )
        self.sampling = sampling

    def chat(self, messages: list[dict], stop: list[str] | None = None, **overrides) -> str:
        params = {**self.sampling, **overrides}
        out = self._llm.create_chat_completion(messages=messages, stop=stop or None, **params)
        return (out["choices"][0]["message"]["content"] or "").strip()
