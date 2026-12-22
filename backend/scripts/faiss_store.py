"""In-memory FAISS store, used only for the FR-31 comparison."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from app.retrieval.vector_store import (
    CollectionNotFoundError,
    SearchHit,
    VectorStore,
)


@dataclass
class _Collection:
    index: Any
    ids: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    metadatas: list[dict[str, Any]] = field(default_factory=list)


class FaissVectorStore(VectorStore):
    """Exact cosine search: FAISS keeps vectors, lists keep the rest."""

    def __init__(self) -> None:
        self._collections: dict[str, _Collection] = {}

    def add_chunks(
        self,
        collection: str,
        ids: Sequence[str],
        texts: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not (len(ids) == len(texts) == len(embeddings) == len(metadatas)):
            raise ValueError("all inputs must have equal length")
        if not ids:
            return
        import faiss  # lazy: not installed in production or CI

        matrix = np.asarray(embeddings, dtype="float32")
        data = self._collections.get(collection)
        if data is None:
            data = _Collection(faiss.IndexFlatIP(matrix.shape[1]))
            self._collections[collection] = data
        data.index.add(matrix)
        data.ids.extend(ids)
        data.texts.extend(texts)
        data.metadatas.extend(dict(m) for m in metadatas)

    def _get(self, collection: str) -> _Collection:
        try:
            return self._collections[collection]
        except KeyError:
            raise CollectionNotFoundError(collection) from None

    def search(
        self,
        collection: str,
        query_embedding: Sequence[float],
        top_k: int = 5,
    ) -> list[SearchHit]:
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        data = self._get(collection)
        query = np.asarray([query_embedding], dtype="float32")
        scores, positions = data.index.search(query, min(top_k, len(data.ids)))
        return [
            SearchHit(
                chunk_id=data.ids[i],
                text=data.texts[i],
                score=float(score),
                metadata=data.metadatas[i],
            )
            for score, i in zip(scores[0], positions[0])
        ]

    def delete_collection(self, collection: str) -> None:
        self._collections.pop(collection, None)

    def save(self, collection: str, folder: Path) -> int:
        """Write the index and its payload; return the size in bytes."""
        import faiss

        data = self._get(collection)
        index_path = folder / f"{collection}.faiss"
        payload_path = folder / f"{collection}.json"
        faiss.write_index(data.index, str(index_path))
        payload = {"ids": data.ids, "texts": data.texts, "metadatas": data.metadatas}
        payload_path.write_text(json.dumps(payload), encoding="utf-8")
        return index_path.stat().st_size + payload_path.stat().st_size
