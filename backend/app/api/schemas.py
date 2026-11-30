"""Validated request and response schemas for the public API."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.services.models import RepoStatus


class RepoCreateRequest(BaseModel):
    url: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
    ]


class RepoCreateResponse(BaseModel):
    repo_id: str
    status: RepoStatus


class RepoDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    repo_id: str
    owner: str
    name: str
    status: RepoStatus
    commit_sha: str | None = None
    file_count: int | None = None
    chunk_count: int | None = None
    error: str | None = None


class QueryRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SourceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    path: str
    snippet: str
    start_line: int | None = None
    end_line: int | None = None
    score: float | None = None


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceItem]


class ApiError(BaseModel):
    code: str
    message: str
    details: list[dict[str, str]] | None = None


class ErrorEnvelope(BaseModel):
    error: ApiError


ERROR_RESPONSES = {
    400: {"model": ErrorEnvelope, "description": "Invalid repository URL."},
    404: {"model": ErrorEnvelope, "description": "Repository not found."},
    409: {
        "model": ErrorEnvelope,
        "description": "Repository is not ready or retry is not allowed.",
    },
    422: {"model": ErrorEnvelope, "description": "Request validation failed."},
    429: {
        "model": ErrorEnvelope,
        "description": "Rate limit exceeded; see Retry-After.",
    },
    500: {"model": ErrorEnvelope, "description": "Unexpected server error."},
}
