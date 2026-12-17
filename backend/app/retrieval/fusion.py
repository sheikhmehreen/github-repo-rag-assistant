"""Reciprocal rank fusion: merge rankings using positions, not raw scores."""

from __future__ import annotations

from collections.abc import Hashable, Sequence

RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[Hashable]], k: int = RRF_K
) -> list[Hashable]:
    """Return keys ordered by the sum of 1 / (k + rank) over all rankings."""
    if k <= 0:
        raise ValueError("k must be positive")
    scores: dict[Hashable, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(dict.fromkeys(ranking), start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    # sorted() is stable, so ties keep first-seen order (vector results first).
    return sorted(scores, key=scores.__getitem__, reverse=True)