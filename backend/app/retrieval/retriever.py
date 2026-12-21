"""Cosine-similarity retriever over an injected vector-search interface.

The threshold is COSINE SIMILARITY, higher is better, in [-1, 1]. Chroma is
configured for cosine space and returns cosine distance, so distance = 1 -
similarity. We convert exactly once in :func:`distance_to_similarity`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Protocol

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keyword_index import KeywordHit
from app.retrieval.reranker import Reranker

logger = logging.getLogger(__name__)
MAX_TOP_K = 20
README_FALLBACK_MIN_SIMILARITY = 0.20
CANDIDATE_POOL = 20


@dataclass(frozen=True)
class RawHit:
    """One vector-store result, containing cosine distance."""

    text: str
    path: str
    start_line: int
    end_line: int
    distance: float


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved chunk that is relevant enough to use."""

    text: str
    path: str
    start_line: int
    end_line: int
    similarity: float | None # None: found by keyword search only
    rerank_score: float | None = None # None: reranking was off or failed


class VectorSearch(Protocol):
    """Interface required by :class:`Retriever`."""

    def query(


        self, repo_id: str, embedding: Sequence[float], top_k: int
    ) -> list[RawHit]: ...


class KeywordSearch(Protocol):
    def search(self, repo_id: str, question: str, limit: int) -> list[KeywordHit]: ...


EmbedQuery = Callable[[str], Sequence[float]]


def distance_to_similarity(distance: float) -> float:
    """Convert Chroma cosine distance to cosine similarity."""
    return 1.0 - distance


def _validate(top_k: int, min_similarity: float) -> None:
    if not 1 <= top_k <= MAX_TOP_K:
        raise ValueError(f"top_k must be between 1 and {MAX_TOP_K}, got {top_k}")
    if not -1.0 <= min_similarity <= 1.0:
        raise ValueError(
            f"min_similarity must be between -1 and 1, got {min_similarity}"
        )


class Retriever:
    """Embed a question, search one repo, and return only strong matches."""


    def __init__(
        self,
        embed_query: EmbedQuery,
        vector_search: VectorSearch,
        *,
        top_k: int = 5,
        min_similarity: float = 0.30,
        keyword_search: KeywordSearch | None = None,
        reranker: Reranker | None = None,
        rerank_candidates: int = CANDIDATE_POOL,
    ) -> None:
        _validate(top_k, min_similarity)
        self._embed_query = embed_query


        self._search = vector_search
        self._top_k = top_k
        self._min_similarity = min_similarity
        self._keywords = keyword_search
        self._reranker = reranker
        self._rerank_candidates = rerank_candidates

    def retrieve(
        self,
        repo_id: str,
        question: str,
        *,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedChunk]:
        """Return relevant chunks, best first (fused rank in hybrid mode)."""
        if not question.strip():
            return []
        k = self._top_k if top_k is None else top_k
        threshold = self._min_similarity if min_similarity is None else min_similarity
        _validate(k, threshold)
        embedding = self._embed_query(question)
        extended = self._keywords is not None or self._reranker is not None
        pool = CANDIDATE_POOL if extended else k
        hits = self._search.query(repo_id, embedding, pool)
        chunks = [
            RetrievedChunk(
                text=hit.text,
                path=hit.path,
                start_line=hit.start_line,
                end_line=hit.end_line,
                similarity=distance_to_similarity(hit.distance),
            )
            for hit in hits
        ]
        passed = [chunk for chunk in chunks if chunk.similarity >= threshold]
        if not passed and min_similarity is None:
            passed = [
                chunk
                for chunk in chunks
                if _is_readme(chunk.path)
                and chunk.similarity >= README_FALLBACK_MIN_SIMILARITY


            ]
        passed.sort(key=lambda chunk: chunk.similarity, reverse=True)
        # Keywords only re-order and add to a relevant result. They never turn a
        # refusal into an answer, because almost any question shares some word.
        if passed and self._keywords is not None:
            passed = self._fuse(repo_id, question, chunks, passed)
        # Reranking only re-orders chunks that already passed the similarity
        # gate, so it can never turn a refusal into an answer either.
        rerank_s = None
        if passed and self._reranker is not None:
            started = time.perf_counter()
            passed = self._rerank(question, passed, max(self._rerank_candidates, k))
            rerank_s = round(time.perf_counter() - started, 3)
        logger.info(
            "retrieval repo_id=%s fetched=%d passed=%d threshold=%.2f",
            repo_id,
            len(chunks),
            len(passed),
            threshold,
            extra={
                "top_similarity": max(
                    (chunk.similarity for chunk in chunks), default=None
                ),
                "reranked": bool(passed) and passed[0].rerank_score is not None,
                "rerank_s": rerank_s,
                "rerank_top": passed[0].rerank_score if passed else None,
            },
        )
        return passed[:k]

    def _rerank(
        self, question: str, passed: list[RetrievedChunk], limit: int
    ) -> list[RetrievedChunk]:
        """Order the best `limit` candidates by reranker score; never raise."""
        head = passed[:limit]
        try:
            scores = self._reranker.score(question, [chunk.text for chunk in head])


            if len(scores) != len(head):
                raise ValueError(f"expected {len(head)} scores, got {len(scores)}")
        except Exception:
            logger.exception("reranker failed; keeping the original order")
            return passed
        ranked = sorted(
            zip(head, scores, strict=True), key=lambda pair: pair[1], reverse=True
        )
        return [replace(chunk, rerank_score=float(score)) for chunk, score in ranked]


    def _fuse(
        self,
        repo_id: str,
        question: str,
        candidates: list[RetrievedChunk],
        passed: list[RetrievedChunk],
    ) -> list[RetrievedChunk]:
        by_key = {_key(chunk): chunk for chunk in candidates}
        keyword_keys = []
        for hit in self._keywords.search(repo_id, question, CANDIDATE_POOL):
            key = _key(hit)
            keyword_keys.append(key)
            by_key.setdefault(
                key,
                RetrievedChunk(
                    hit.text, hit.path, hit.start_line, hit.end_line, None
                ),
            )
        order = reciprocal_rank_fusion([[_key(c) for c in passed], keyword_keys])
        return [by_key[key] for key in order]

    def closest_paths(self, repo_id: str, question: str, limit: int = 3) -> list[str]:
        """Paths of the best matches, even below the threshold (for not-found)."""
        if not question.strip():
            return []
        hits = self._search.query(repo_id, self._embed_query(question), self._top_k)
        return list(dict.fromkeys(hit.path for hit in hits if hit.path))[:limit]


def _key(item: RetrievedChunk | KeywordHit) -> tuple[str, int, int]:
    return (item.path, item.start_line, item.end_line)


def _is_readme(path: str) -> bool:
    filename = PurePosixPath(path.replace("\\", "/")).name.casefold()
    return filename == "readme" or filename.startswith("readme.")
