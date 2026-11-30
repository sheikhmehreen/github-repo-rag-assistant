import re

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_repo_service
from app.core.exceptions import InvalidRepoUrlError
from app.main import app
from app.services.models import (
    IngestionResult,
    QueryResult,
    RepoRecord,
    RepoStatus,
    SourceChunk,
)
from app.services.repo_service import RepoService

_URL = re.compile(
    r"^https://github\.com/(?P<owner>[\w.-]+)/(?P<name>[\w.-]+?)(?:\.git)?/?$"
)


def fake_parse_url(url: str) -> tuple[str, str]:
    match = _URL.match(url.strip())
    if not match:
        raise InvalidRepoUrlError()
    return match["owner"], match["name"]


class FakeStore:
    def __init__(self) -> None:
        self.records: dict[str, RepoRecord] = {}
        self.history: dict[str, list[RepoStatus]] = {}
        self._seq = 0

    def create_or_get(self, owner: str, name: str) -> tuple[RepoRecord, bool]:
        for record in self.records.values():
            if record.owner == owner.lower() and record.name == name.lower():
                return record, False
        self._seq += 1
        repo_id = f"repo-{self._seq}"
        record = RepoRecord(
            repo_id=repo_id,
            owner=owner.lower(),
            name=name.lower(),
            status=RepoStatus.PENDING,
        )
        self.records[repo_id] = record
        self.history[repo_id] = [RepoStatus.PENDING]
        return record, True

    def get(self, repo_id: str) -> RepoRecord | None:
        return self.records.get(repo_id)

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
        record = self.records[repo_id]
        record.status = status
        record.error = error
        if commit_sha is not None:
            record.commit_sha = commit_sha
        if file_count is not None:
            record.file_count = file_count
        if chunk_count is not None:
            record.chunk_count = chunk_count
        self.history[repo_id].append(status)

    def reset_failed(self, repo_id: str) -> bool:
        record = self.records.get(repo_id)
        if record is None or record.status is not RepoStatus.FAILED:
            return False
        record.status = RepoStatus.PENDING
        record.error = None
        self.history[repo_id].append(RepoStatus.PENDING)
        return True


class FakePipeline:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, repo_id: str, owner: str, name: str) -> IngestionResult:
        self.calls.append((repo_id, owner, name))
        if self.error is not None:
            raise self.error
        return IngestionResult(commit_sha="a1b2c3d", file_count=12, chunk_count=87)


def fake_query_engine(_repo_id: str, question: str) -> QueryResult:
    return QueryResult(
        answer=f"Echo: {question}",
        sources=[
            SourceChunk(
                path="src/app.py",
                snippet="def main(): ...",
                start_line=10,
                end_line=24,
                score=0.83,
            )
        ],
    )


@pytest.fixture(autouse=True)
def reset_rate_limiters():
    from app.core.rate_limit import ingest_limiter, query_limiter

    ingest_limiter.reset()
    query_limiter.reset()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
def pipeline() -> FakePipeline:
    return FakePipeline()


@pytest.fixture
def service(store: FakeStore, pipeline: FakePipeline) -> RepoService:
    return RepoService(
        store=store,
        parse_url=fake_parse_url,
        pipeline=pipeline,
        query_engine=fake_query_engine,
    )


@pytest.fixture
def client(service: RepoService):
    app.dependency_overrides[get_repo_service] = lambda: service
    test_client = TestClient(app)
    yield test_client
    test_client.close()
