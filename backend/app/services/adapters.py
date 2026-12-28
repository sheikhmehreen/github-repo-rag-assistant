"""Glue Epic 6 service contracts to the repository's existing Epic 2-5 code."""

from __future__ import annotations

from app.core.config import get_settings
from app.core.exceptions import (
    IngestionFailedError,
    InvalidRepoUrlError,
    InvalidUrlError,
)
from app.database.models import RepoStatus as DatabaseRepoStatus
from app.database.repository import RepoNotFoundError as DatabaseRepoNotFoundError
from app.generation.query_service import build_default_query_service
from app.ingestion.error_messages import public_ingestion_error
from app.ingestion.pipeline import IngestionPipeline, RepoTooLargeError
from app.ingestion.url_validator import validate_github_url
from app.ingestion.wiring import build_pipeline, get_repository
from app.services.models import (
    IngestionResult,
    QueryResult,
    RepoRecord,
    RepoStatus,
    SourceChunk,
)
from app.services.repo_service import RepoService

_TO_DATABASE_STATUS = {
    RepoStatus.PENDING: DatabaseRepoStatus.PENDING,
    RepoStatus.INGESTING: DatabaseRepoStatus.PROCESSING,
    RepoStatus.READY: DatabaseRepoStatus.READY,
    RepoStatus.FAILED: DatabaseRepoStatus.FAILED,
}


def _to_api_record(record) -> RepoRecord:
    status = (
        RepoStatus.INGESTING
        if record.status is DatabaseRepoStatus.PROCESSING
        else RepoStatus(record.status.value)
    )
    return RepoRecord(
        repo_id=record.repo_id,
        owner=record.owner,
        name=record.name,
        status=status,
        commit_sha=record.commit_sha or None,
        file_count=record.files_count,
        chunk_count=record.chunks_count,
        error=record.error,
    )


class SqliteRepoStore:
    def __init__(self) -> None:
        self._repository = get_repository()

    def create_or_get(self, owner: str, name: str) -> tuple[RepoRecord, bool]:
        record, created = self._repository.create_api_record(owner, name)
        return _to_api_record(record), created

    def recover_interrupted(self) -> list[str]:
        return self._repository.recover_interrupted_api_jobs()

    def get(self, repo_id: str) -> RepoRecord | None:
        try:
            return _to_api_record(self._repository.get(repo_id))
        except DatabaseRepoNotFoundError:
            return None

    def set_status(
        self,
        repo_id: str,
        status: RepoStatus,
        *,
        commit_sha: str | None = None,
        file_count: int | None = None,
        chunk_count: int | None = None,
        error: str | None = None,
    ) -> None:
        self._repository.set_job_state(
            repo_id,
            _TO_DATABASE_STATUS[status],
            commit_sha=commit_sha,
            files_count=file_count,
            chunks_count=chunk_count,
            error=error,
        )

    def reset_failed(self, repo_id: str) -> bool:
        return self._repository.reset_failed(repo_id)


def _pipeline_runner() -> IngestionPipeline:
    return build_pipeline()


def build_repo_service() -> RepoService:
    def parse_url(url: str) -> tuple[str, str]:
        try:
            parsed = validate_github_url(url)
        except InvalidUrlError as exc:
            raise InvalidRepoUrlError(str(exc)) from exc
        return parsed.owner, parsed.repo

    def run_pipeline(repo_id: str, _owner: str, _name: str) -> IngestionResult:
        try:
            record = _pipeline_runner().run_registered(repo_id)
        except RepoTooLargeError as exc:
            raise IngestionFailedError(public_ingestion_error(str(exc))) from exc
        if record.status is DatabaseRepoStatus.FAILED:
            raise IngestionFailedError(public_ingestion_error(record.error))
        return IngestionResult(
            commit_sha=record.commit_sha,
            file_count=record.files_count,
            chunk_count=record.chunks_count,
        )

    query_service = build_default_query_service(get_settings())

    def query_engine(repo_id: str, question: str) -> QueryResult:
        result = query_service.query(repo_id, question)
        return QueryResult(
            answer=result.answer,
            sources=[
                SourceChunk(
                    path=source.path,
                    snippet=source.snippet,
                    start_line=source.start_line,
                    end_line=source.end_line,
                    score=source.score,
                )
                for source in result.citations
            ],
        )

    return RepoService(
        store=SqliteRepoStore(),
        parse_url=parse_url,
        pipeline=run_pipeline,
        query_engine=query_engine,
    )
