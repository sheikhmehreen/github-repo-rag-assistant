"""Repository-aware retrieval and answer generation orchestration."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.config import Settings
from app.database.models import RepoStatus
from app.database.repository import RepoNotFoundError as DatabaseRepoNotFoundError
from app.database.repository import RepoRepository
from app.generation.answer_template import AnswerTemplate
from app.generation.citations import Citation, CitationBuilder
from app.generation.errors import (
    QuestionInvalidError,
    QuestionTooLongError,
    RepoNotFoundError,
    RepoNotReadyError,
)
from app.generation.llm_client import LLMClient, build_llm_client
from app.generation.not_found import NotFoundMessage
from app.generation.prompt_builder import NOT_FOUND_ANSWER, PromptBuilder
from app.retrieval.chroma_search import ChromaVectorSearch
from app.retrieval.embedding_service import EmbeddingService
from app.retrieval.overview import (
    ChromaOverviewSource,
    OverviewLoader,
    is_overview_question,
    merge_chunks,
)
from app.retrieval.reranker import Reranker
from app.retrieval.retriever import Retriever

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class QueryResult:
    answer: str
    citations: list[Citation] = field(default_factory=list)
    found: bool = True


class QueryService:
    def __init__(
        self,
        retriever: Retriever,
        repo_status: Callable[[str], object],
        llm: LLMClient,
        prompt_builder: PromptBuilder,
        citation_builder: CitationBuilder,
        *,
        max_question_chars: int = 1000,
        overview_loader: OverviewLoader | None = None,
    ) -> None:
        self._retriever = retriever
        self._repo_status = repo_status
        self._llm = llm
        self._prompts = prompt_builder
        self._citations = citation_builder
        self._template = AnswerTemplate()
        self._not_found = NotFoundMessage()
        self._overview = overview_loader
        self._max_question_chars = max_question_chars

    def query(self, repo_id: str, question: str) -> QueryResult:
        if not question or not question.strip():
            raise QuestionInvalidError()
        if len(question) > self._max_question_chars:
            raise QuestionTooLongError()
        try:
            status = self._repo_status(repo_id)
        except (DatabaseRepoNotFoundError, KeyError) as exc:
            raise RepoNotFoundError() from exc
        if isinstance(status, RepoStatus):
            status = status.value
        if status is None:
            raise RepoNotFoundError()
        if status != "ready":
            raise RepoNotReadyError()
        timings: dict[str, float] = {}
        chunks: list = []
        is_overview = False
        outcome = "error"
        started = time.perf_counter()
        try:
            chunks = self._retriever.retrieve(repo_id, question)
            overview = None
            if self._overview is not None and is_overview_question(question):
                overview = self._overview.load(repo_id)
                is_overview = overview is not None
            if overview is not None:
                chunks = merge_chunks(overview.readme, chunks)
            timings["retrieval_s"] = round(time.perf_counter() - started, 3)
            if not chunks:
                outcome = "no_chunks"
                closest = self._retriever.closest_paths(repo_id, question)
                return QueryResult(self._not_found.build(closest), [], False)
            prompt = self._prompts.build(
                question, chunks, overview.tree if overview is not None else ""
            )
            llm_started = time.perf_counter()
            try:
                answer = self._llm.generate(prompt.system, prompt.user)
            finally:
                timings["llm_s"] = round(time.perf_counter() - llm_started, 3)
            if not self._template.is_refusal(answer, NOT_FOUND_ANSWER):
                citations = self._citations.build(prompt.used_chunks)
                formatted = self._template.render(answer, citations)
                if formatted is not None:
                    outcome = "answered"
                    return QueryResult(formatted, citations, True)
            outcome = "not_found"
            closest = [chunk.path for chunk in prompt.used_chunks]
            return QueryResult(self._not_found.build(closest), [], False)
        finally:
            logger.info(
                "query_timing",
                extra={
                    "repo_id": repo_id,
                    "question_chars": len(question),
                    "outcome": outcome,
                    "overview": is_overview,
                    "total_s": round(time.perf_counter() - started, 3),
                    "chunks": [
                        {
                            "path": c.path,
                            "score": None
                            if c.similarity is None
                            else round(c.similarity, 3),
                            "rerank": None
                            if c.rerank_score is None
                            else round(c.rerank_score, 3),
                        }
                        for c in chunks
                    ],
                    **timings,
                },
            )


def build_reranker(
    settings: Settings,
    factory: Callable[[str, int], Reranker] | None = None,
) -> Reranker | None:
    """Return a loaded reranker, or None when it is off or cannot be loaded."""
    if not settings.rerank_enabled:
        return None
    if factory is None:
        from app.retrieval.reranker import CrossEncoderReranker

        factory = CrossEncoderReranker
    try:
        reranker = factory(settings.rerank_model_name, settings.rerank_batch_size)
        reranker.warm_up()
    except Exception:
        # A missing model must not stop the service: answer without reranking.
        logger.exception("reranker could not be loaded; reranking is off")
        return None
    return reranker


def build_query_service(
    settings: Settings,
    embed_query: Callable[[str], list[float]],
    chroma_client: object,
    collection_name_for: Callable[[str], str],
    repo_status: Callable[[str], object],
    llm: LLMClient | None = None,
) -> QueryService:
    from app.retrieval.keyword_index import SqliteKeywordIndex
    from app.retrieval.retriever import Retriever

    def timed_embed(text: str) -> list[float]:
        started = time.perf_counter()
        try:
            return embed_query(text)
        finally:
            elapsed = round(time.perf_counter() - started, 3)
            logger.info("query_embedding", extra={"embed_s": elapsed})

    retriever = Retriever(
        timed_embed,
        ChromaVectorSearch(chroma_client, collection_name_for),
        top_k=settings.retrieval_top_k,
        min_similarity=settings.retrieval_min_similarity,
        keyword_search=SqliteKeywordIndex(settings.keyword_index_path)
        if settings.hybrid_search
        else None,
        reranker=build_reranker(settings),
        rerank_candidates=settings.rerank_candidates,
    )
    return QueryService(
        retriever,
        repo_status,
        llm or build_llm_client(settings),
        PromptBuilder(settings.max_prompt_chars),
        CitationBuilder(),
        max_question_chars=settings.max_question_chars,
        overview_loader=OverviewLoader(
            ChromaOverviewSource(chroma_client, collection_name_for)
        ),
    )


def build_default_query_service(
    settings: Settings, llm: LLMClient | None = None
) -> QueryService:
    embedding = EmbeddingService(
        settings.embedding_model_name, settings.embedding_batch_size
    )
    from app.retrieval.vector_store import ChromaVectorStore, collection_name_for

    store = ChromaVectorStore(settings.chroma_persist_dir)
    repository = RepoRepository(settings.sqlite_path)
    return build_query_service(
        settings,
        embedding.embed_query,
        store._client,
        collection_name_for,
        lambda repo_id: repository.get(repo_id).status,
        llm,
    )
