"""API-facing domain values, independent of persistence and HTTP schemas."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class RepoStatus(StrEnum):
    PENDING = "pending"
    INGESTING = "ingesting"
    READY = "ready"
    FAILED = "failed"


@dataclass(slots=True)
class RepoRecord:
    repo_id: str
    owner: str
    name: str
    status: RepoStatus
    commit_sha: str | None = None
    file_count: int | None = None
    chunk_count: int | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class IngestionResult:
    commit_sha: str
    file_count: int
    chunk_count: int


@dataclass(frozen=True, slots=True)
class SourceChunk:
    path: str
    snippet: str
    start_line: int | None = None
    end_line: int | None = None
    score: float | None = None


@dataclass(frozen=True, slots=True)
class QueryResult:
    answer: str
    sources: list[SourceChunk] = field(default_factory=list)
