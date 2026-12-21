"""Cross-encoder reranker: score (question, chunk) pairs for relevance.

The vector search compares two separate embeddings. A cross-encoder reads the
question and one chunk together, so it is slower but usually better at
ordering a short list of candidates. Only the ORDER of the scores is used.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

DEFAULT_RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
MAX_PAIR_TOKENS = 512


class Reranker(Protocol):
    """Interface required by :class:`app.retrieval.retriever.Retriever`."""

    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    """One lazy, thread-safe cross-encoder running on the CPU."""

    def __init__(
        self, model_name: str = DEFAULT_RERANK_MODEL, batch_size: int = 16
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._model_name = model_name
        self._batch_size = batch_size
        self._model: CrossEncoder | None = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def warm_up(self) -> None:
        """Load the model before the first question arrives."""
        self._get_model()

    def _get_model(self) -> CrossEncoder:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    self._model = CrossEncoder(
                        self._model_name,
                        device="cpu",
                        max_length=MAX_PAIR_TOKENS,
                    )
        return self._model

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        """Return one relevance score per text, in the same order. Higher is better."""
        if not texts:
            return []
        scores = self._get_model().predict(
            [(question, text) for text in texts],
            batch_size=self._batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return [float(value) for value in scores]
