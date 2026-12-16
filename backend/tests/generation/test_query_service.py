import pytest

from app.core.config import Settings
from app.database.models import RepoStatus
from app.database.repository import RepoNotFoundError as DatabaseNotFound
from app.generation.citations import CitationBuilder
from app.generation.errors import (
    QuestionInvalidError,
    QuestionTooLongError,
    RepoNotFoundError,
    RepoNotReadyError,
)
from app.generation.llm_client import FakeLLMClient
from app.generation.not_found import NARROW_HINT
from app.generation.prompt_builder import NOT_FOUND_ANSWER, PromptBuilder
from app.generation.query_service import QueryService, build_query_service
from app.retrieval.overview import OverviewLoader
from app.retrieval.retriever import RawHit, RetrievedChunk, Retriever


class Search:
    def __init__(self, hits):
        self.hits = hits

    def query(self, repo_id, embedding, top_k):
        return self.hits[:top_k]


class Collection:
    def query(self, **kwargs):
        return {
            "documents": [["login uses JWT"]],
            "metadatas": [[{"file_path": "auth.py", "start_line": 4, "end_line": 8}]],
            "distances": [[0.05]],
        }


class Chroma:
    def get_collection(self, name):
        return Collection()


def make_service(
    status=RepoStatus.READY,
    answer="JWT is used.",
    hits=None,
    max_chars=100,
    overview_loader=None,
):
    search = Search(
        hits if hits is not None else [RawHit("login uses JWT", "auth.py", 4, 8, 0.05)]
    )
    retriever = Retriever(lambda _q: [1.0], search, min_similarity=0.3)
    llm = FakeLLMClient(answer)
    service = QueryService(
        retriever,
        lambda _id: status,
        llm,
        PromptBuilder(),
        CitationBuilder(),
        max_question_chars=max_chars,
        overview_loader=overview_loader,
    )
    return service, llm


def test_query_returns_answer_and_citation_from_used_chunk():
    service, llm = make_service()
    result = service.query("repo", "How does login work?")
    assert result.answer.startswith("**Answer:** JWT is used.")
    assert "- `auth.py:4-8`" in result.answer
    assert result.found is True
    assert [citation.label for citation in result.citations] == ["auth.py:4-8"]
    assert "login uses JWT" in llm.calls[0][1]


def test_empty_retrieval_returns_canonical_answer_without_llm():
    service, llm = make_service(hits=[])
    result = service.query("repo", "unrelated")
    assert result.answer.startswith(NOT_FOUND_ANSWER)
    assert NARROW_HINT in result.answer
    assert result.citations == [] and result.found is False
    assert llm.calls == []


def test_not_found_llm_answer_is_canonical_and_has_no_citations():
    service, _ = make_service(answer=f"{NOT_FOUND_ANSWER} extra")
    result = service.query("repo", "question")
    assert result.answer.startswith(NOT_FOUND_ANSWER)
    assert "- `auth.py`" in result.answer
    assert result.found is False
    assert result.citations == []


@pytest.mark.parametrize(
    "question,error", [(" ", QuestionInvalidError), ("x" * 101, QuestionTooLongError)]
)
def test_question_validation_precedes_repo_lookup(question, error):
    service, _ = make_service(max_chars=100)
    with pytest.raises(error):
        service.query("repo", question)


def test_missing_and_not_ready_repos_are_rejected():
    missing = QueryService(
        Retriever(lambda _q: [1], Search([])),
        lambda _id: (_ for _ in ()).throw(DatabaseNotFound("x")),
        FakeLLMClient(),
        PromptBuilder(),
        CitationBuilder(),
    )
    with pytest.raises(RepoNotFoundError):
        missing.query("x", "q")
    service, _ = make_service(status=RepoStatus.PROCESSING)
    with pytest.raises(RepoNotReadyError):
        service.query("repo", "q")


def test_factory_wires_chroma_fake_and_settings():
    service = build_query_service(
        Settings(retrieval_min_similarity=0.3),
        lambda _q: [1.0],
        Chroma(),
        lambda repo: f"repo_{repo}",
        lambda _id: "ready",
        FakeLLMClient(),
    )
    assert (
        service.query("abc", "how does login work?").citations[0].label == "auth.py:4-8"
    )


def test_below_threshold_reply_lists_closest_files_without_llm():
    weak = [
        RawHit("misc", "notes.py", 1, 2, 0.9),
        RawHit("misc", "notes.py", 3, 4, 0.8),
    ]
    service, llm = make_service(hits=weak)
    result = service.query("repo", "unrelated")
    assert result.found is False and llm.calls == []
    assert result.answer.endswith("**Closest files:**\n- `notes.py`")


class FakeOverviewSource:
    def paths(self, repo_id):
        return ["README.md", "src/app.py"]

    def readme_chunks(self, repo_id, path, limit):
        return [RetrievedChunk("A tiny web app.", "README.md", 1, 5, 1.0)]


def test_overview_question_uses_readme_and_tree_even_below_threshold():
    service, llm = make_service(
        hits=[],
        answer="It is a tiny web app.",
        overview_loader=OverviewLoader(FakeOverviewSource()),
    )
    result = service.query("repo", "What does this repo do?")
    assert result.found is True
    assert [c.label for c in result.citations] == ["README.md:1-5"]
    assert "<file_tree>" in llm.calls[0][1] and "src/" in llm.calls[0][1]


def test_ordinary_question_does_not_load_the_overview():
    service, _ = make_service(
        hits=[], overview_loader=OverviewLoader(FakeOverviewSource())
    )
    assert service.query("repo", "How does login work?").found is False
