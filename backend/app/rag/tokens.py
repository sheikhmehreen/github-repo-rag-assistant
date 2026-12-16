"""Token counting with the embedding model's own tokenizer."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

MAX_EMBEDDING_TOKENS = 256


@lru_cache(maxsize=4)
def _tokenizer(model_name: str) -> Any:
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_name)


class TokenCounter:
    """Callable that returns how many tokens a text uses."""

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name

    def __call__(self, text: str) -> int:
        tokenizer = _tokenizer(self._model_name)
        return len(tokenizer.encode(text, add_special_tokens=False, verbose=False))
