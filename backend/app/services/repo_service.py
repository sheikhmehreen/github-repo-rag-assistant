"""Orchestration rules for repository submission, ingestion, retry, and query."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Protocol

from app.core.exceptions import (
    AppError,
    RepoNotFoundError,
    RepoNotReadyError,
    RetryNotAllowedError,
)
from app.services.models import IngestionResult, QueryResult, RepoRecord, RepoStatus

logger = logging.getLogger(__name__)
GENERIC_INGESTION_ERROR = "Ingestion failed unexpectedly. Please retry in a moment."


class RepoStore(Protocol):
    def create_or_get(self, owner: str, name: str) -> tuple[RepoRecord, bool]: ...

    def recover_interrupted(self) -> list[str]: ...

    def get(self, repo_id: str) -> RepoRecord | None: ...

    def set_status(
        self,
        repo_id: str,
        status: RepoStatus,
        *,
        commit_sha: str | None = None,
        file_count: int | None = None,
        chunk_count: int | None = None,
        error: str | None = None,
    ) -> None: ...

    def reset_failed(self, repo_id: str) -> bool: ...


UrlParser = Callable[[str], tuple[str, str]]
IngestionRunner = Callable[[str, str, str], IngestionResult]
QueryEngine = Callable[[str, str], QueryResult]


def _public_message(exc: Exception) -> str:
    return exc.message if isinstance(exc, AppError) else GENERIC_INGESTION_ERROR


class RepoService:
    def __init__(
        self,
        *,
        store: RepoStore,
        parse_url: UrlParser,
        pipeline: IngestionRunner,
        query_engine: QueryEngine,
    ) -> None:
        self._store = store
        self._parse_url = parse_url
        self._pipeline = pipeline
        self._query_engine = query_engine

    def submit(self, url: str) -> tuple[RepoRecord, bool]:
        owner, name = self._parse_url(url)
        return self._store.create_or_get(owner, name)

    def recover_interrupted(self) -> list[str]:
        return self._store.recover_interrupted()

    def get(self, repo_id: str) -> RepoRecord:
        record = self._store.get(repo_id)
        if record is None:
            raise RepoNotFoundError(f"Repository '{repo_id}' was not found.")
        return record

    def run_ingestion(self, repo_id: str) -> None:
        record = self._store.get(repo_id)
        if record is None:
            logger.warning("ingestion skipped, unknown repo_id=%s", repo_id)
            return
        self._store.set_status(repo_id, RepoStatus.INGESTING)
        try:
            result = self._pipeline(repo_id, record.owner, record.name)
        except Exception as exc:  # a background job has no caller to catch failures
            logger.exception("ingestion failed repo_id=%s", repo_id)
            self._store.set_status(
                repo_id, RepoStatus.FAILED, error=_public_message(exc)
            )
            return
        self._store.set_status(
            repo_id,
            RepoStatus.READY,
            commit_sha=result.commit_sha,
            file_count=result.file_count,
            chunk_count=result.chunk_count,
        )
        logger.info(
            "ingestion finished repo_id=%s chunks=%s", repo_id, result.chunk_count
        )

    def retry(self, repo_id: str) -> RepoRecord:
        self.get(repo_id)
        if not self._store.reset_failed(repo_id):
            current = self.get(repo_id).status.value
            raise RetryNotAllowedError(
                f"Only failed repositories can be retried (current status: {current})."
            )
        return self.get(repo_id)

    def query(self, repo_id: str, question: str) -> QueryResult:
        record = self.get(repo_id)
        if record.status is not RepoStatus.READY:
            raise RepoNotReadyError(
                f"Repository is not ready for questions (status: {record.status.value})."
            )
        return self._query_engine(repo_id, question)
