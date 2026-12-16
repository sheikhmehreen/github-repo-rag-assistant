import logging

import pytest

from app.generation.citations import CitationBuilder
from app.generation.llm_client import FakeLLMClient
from app.generation.prompt_builder import PromptBuilder
from app.generation.query_service import QueryService
from app.retrieval.retriever import RawHit, Retriever

HIT = RawHit("login uses JWT", "auth.py", 4, 8, 0.05)


class Search:
    def __init__(self, hits):
        self.hits = hits

    def query(self, repo_id, embedding, top_k):
        return self.hits[:top_k]


class BrokenLLM:
    def generate(self, system, user):
        raise TimeoutError("slow model")


def make_service(llm, hits):
    retriever = Retriever(lambda _q: [1.0], Search(hits), min_similarity=0.3)
    return QueryService(
        retriever, lambda _id: "ready", llm, PromptBuilder(), CitationBuilder()
    )


def run(service, caplog):
    with caplog.at_level(logging.INFO, logger="app.generation.query_service"):
        service.query("repo", "How does login work?")


def timing(caplog):
    return next(r for r in caplog.records if r.getMessage() == "query_timing")


def test_answer_logs_stage_times_and_chunks(caplog):
    run(make_service(FakeLLMClient("JWT is used."), [HIT]), caplog)
    record = timing(caplog)
    assert record.outcome == "answered"
    assert record.retrieval_s >= 0
    assert record.llm_s >= 0
    assert record.total_s >= 0
    assert record.chunks[0]["path"] == "auth.py"


def test_llm_failure_is_still_logged(caplog):
    with pytest.raises(TimeoutError):
        run(make_service(BrokenLLM(), [HIT]), caplog)
    record = timing(caplog)
    assert record.outcome == "error"
    assert record.llm_s >= 0


def test_no_chunks_is_logged_without_llm_time(caplog):
    run(make_service(FakeLLMClient("unused"), []), caplog)
    record = timing(caplog)
    assert record.outcome == "no_chunks"
    assert not hasattr(record, "llm_s")
