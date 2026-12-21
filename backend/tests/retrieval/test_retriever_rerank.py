import logging
import math

import pytest

from app.retrieval.keyword_index import KeywordHit
from app.retrieval.retriever import RawHit, Retriever

QUESTION = "how does login work?"
CHUNKS = [
    # (vector, text, path, start, end)
    ((0.99, 0.05, 0.0), "login step one", "app/a.py", 1, 10),
    ((0.95, 0.20, 0.0), "login step two", "app/b.py", 1, 10),
    ((0.90, 0.30, 0.0), "login step three", "app/c.py", 1, 10),
    ((0.10, 0.95, 0.0), "database setup", "app/db.py", 1, 10),
]


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


class FakeVectorSearch:
    def __init__(self, items=CHUNKS):
        self.items = items
        self.calls = []

    def query(self, repo_id, embedding, top_k):
        self.calls.append(top_k)
        hits = [
            RawHit(text, path, start, end, 1.0 - _cosine(vec, embedding))
            for vec, text, path, start, end in self.items
        ]
        hits.sort(key=lambda hit: hit.distance)
        return hits[:top_k]


class FakeReranker:
    """Scores a chunk by a fixed table, so tests control the new order."""


    def __init__(self, table):
        self.table = table
        self.calls = []

    def score(self, question, texts):
        self.calls.append(list(texts))
        return [self.table.get(text, 0.0) for text in texts]


class BrokenReranker:
    def score(self, question, texts):
        raise RuntimeError("model crashed")


class WrongCountReranker:
    def score(self, question, texts):
        return [1.0]


class FakeKeywords:
    def __init__(self, hits):
        self.hits = hits

    def search(self, repo_id, question, limit):
        return self.hits[:limit]


def _retriever(reranker=None, keywords=None, **kwargs):
    search = FakeVectorSearch()
    retriever = Retriever(
        lambda _q: (1.0, 0.0, 0.0),
        search,
        reranker=reranker,
        keyword_search=keywords,
        **kwargs,
    )
    return retriever, search


def test_without_reranker_the_search_pool_is_unchanged():
    retriever, search = _retriever(top_k=2)
    result = retriever.retrieve("r", QUESTION)
    assert search.calls == [2]
    assert [chunk.path for chunk in result] == ["app/a.py", "app/b.py"]
    assert all(chunk.rerank_score is None for chunk in result)


def test_reranker_changes_the_order_and_sets_scores():
    reranker = FakeReranker({"login step three": 0.9, "login step one": 0.5})
    retriever, search = _retriever(reranker=reranker, top_k=3)
    result = retriever.retrieve("r", QUESTION)
    assert search.calls == [20] # a wider candidate pool is fetched
    assert [chunk.path for chunk in result] == ["app/c.py", "app/a.py", "app/b.py"]
    assert result[0].rerank_score == pytest.approx(0.9)
    assert result[0].similarity is not None # the cosine score is kept


def test_reranker_can_pick_a_chunk_from_outside_the_vector_top_k():
    # top_k is 1: plain vector search would return app/a.py. The reranker sees
    # all three relevant candidates and prefers app/c.py.
    reranker = FakeReranker({"login step three": 0.9})
    retriever, _ = _retriever(reranker=reranker, top_k=1)
    result = retriever.retrieve("r", QUESTION)
    assert [chunk.path for chunk in result] == ["app/c.py"]


def test_reranker_never_turns_a_refusal_into_an_answer():
    reranker = FakeReranker({})
    retriever, _ = _retriever(reranker=reranker, min_similarity=0.999)
    assert retriever.retrieve("r", QUESTION) == []
    assert reranker.calls == [] # not even called


def test_only_the_configured_number_of_candidates_is_reranked():
    reranker = FakeReranker({})
    retriever, _ = _retriever(reranker=reranker, top_k=1, rerank_candidates=2)
    retriever.retrieve("r", QUESTION)
    assert len(reranker.calls[0]) == 2


def test_candidates_never_drop_below_top_k():
    reranker = FakeReranker({})
    retriever, _ = _retriever(reranker=reranker, top_k=3, rerank_candidates=1)
    result = retriever.retrieve("r", QUESTION)
    assert len(reranker.calls[0]) == 3
    assert len(result) == 3


@pytest.mark.parametrize("broken", [BrokenReranker(), WrongCountReranker()])
def test_a_failing_reranker_keeps_the_original_order(broken):
    retriever, _ = _retriever(reranker=broken, top_k=3)
    result = retriever.retrieve("r", QUESTION)
    assert [chunk.path for chunk in result] == ["app/a.py", "app/b.py", "app/c.py"]
    assert all(chunk.rerank_score is None for chunk in result)


def test_rerank_works_on_the_hybrid_result_too():
    keyword_only = KeywordHit("exact term here", "docs/exact.md", 1, 5)
    reranker = FakeReranker({"exact term here": 0.99})
    retriever, _ = _retriever(
        reranker=reranker, keywords=FakeKeywords([keyword_only]), top_k=3
    )
    result = retriever.retrieve("r", QUESTION)
    assert result[0].path == "docs/exact.md"
    assert result[0].similarity is None
    assert result[0].rerank_score == pytest.approx(0.99)


def test_retrieval_log_records_rerank_time_and_top_similarity():
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger("app.retrieval.retriever")
    handler = Capture()
    logger.addHandler(handler)
    previous = logger.level
    logger.setLevel(logging.INFO)


    try:
        reranker = FakeReranker({"login step two": 0.8})
        retriever, _ = _retriever(reranker=reranker, top_k=3)
        retriever.retrieve("r", QUESTION)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)
    record = next(r for r in records if r.getMessage().startswith("retrieval repo_id"))
    assert record.reranked is True
    assert record.rerank_s >= 0
    assert record.rerank_top == pytest.approx(0.8)
    assert record.top_similarity > 0.9
