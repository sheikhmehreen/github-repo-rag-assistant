"""Repository submission, polling, and retry endpoints."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends

from app.api.deps import get_repo_service
from app.api.schemas import (
    ERROR_RESPONSES,
    RepoCreateRequest,
    RepoCreateResponse,
    RepoDetailResponse,
)
from app.core.rate_limit import limit_ingest
from app.services.repo_service import RepoService

router = APIRouter(prefix="/api/repos", tags=["repos"])
RepoServiceDep = Annotated[RepoService, Depends(get_repo_service)]


@router.post(
    "",
    status_code=202,
    response_model=RepoCreateResponse,
    responses={
        400: ERROR_RESPONSES[400],
        422: ERROR_RESPONSES[422],
        429: ERROR_RESPONSES[429],
        500: ERROR_RESPONSES[500],
    },
    dependencies=[Depends(limit_ingest)],
)
def create_repo(
    body: RepoCreateRequest,
    background_tasks: BackgroundTasks,
    service: RepoServiceDep,
) -> RepoCreateResponse:
    record, created = service.submit(body.url)
    if created:
        background_tasks.add_task(service.run_ingestion, record.repo_id)
    return RepoCreateResponse(repo_id=record.repo_id, status=record.status)


@router.get(
    "/{repo_id}",
    response_model=RepoDetailResponse,
    responses={
        404: ERROR_RESPONSES[404],
        422: ERROR_RESPONSES[422],
        500: ERROR_RESPONSES[500],
    },
)
def get_repo(
    repo_id: str,
    service: RepoServiceDep,
) -> RepoDetailResponse:
    return RepoDetailResponse.model_validate(service.get(repo_id))


@router.post(
    "/{repo_id}/retry",
    status_code=202,
    response_model=RepoCreateResponse,
    responses={
        404: ERROR_RESPONSES[404],
        409: ERROR_RESPONSES[409],
        422: ERROR_RESPONSES[422],
        429: ERROR_RESPONSES[429],
        500: ERROR_RESPONSES[500],
    },
    dependencies=[Depends(limit_ingest)],
)
def retry_repo(
    repo_id: str,
    background_tasks: BackgroundTasks,
    service: RepoServiceDep,
) -> RepoCreateResponse:
    record = service.retry(repo_id)
    background_tasks.add_task(service.run_ingestion, record.repo_id)
    return RepoCreateResponse(repo_id=record.repo_id, status=record.status)
