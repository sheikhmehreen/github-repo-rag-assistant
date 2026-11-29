"""Question answering endpoint for ready repositories."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_repo_service
from app.api.schemas import ERROR_RESPONSES, QueryRequest, QueryResponse, SourceItem
from app.core.config import get_settings
from app.core.exceptions import QuestionTooLongError
from app.core.rate_limit import limit_query
from app.services.repo_service import RepoService

router = APIRouter(prefix="/api/repos", tags=["query"])
RepoServiceDep = Annotated[RepoService, Depends(get_repo_service)]


@router.post(
    "/{repo_id}/query",
    response_model=QueryResponse,
    responses={
        404: ERROR_RESPONSES[404],
        409: ERROR_RESPONSES[409],
        422: ERROR_RESPONSES[422],
        429: ERROR_RESPONSES[429],
        500: ERROR_RESPONSES[500],
        502: {
            "model": ERROR_RESPONSES[500]["model"],
            "description": "The language model request failed.",
        },
    },
    dependencies=[Depends(limit_query)],
)
def query_repo(
    repo_id: str,
    body: QueryRequest,
    service: RepoServiceDep,
) -> QueryResponse:
    limit = get_settings().max_question_length
    if len(body.question) > limit:
        raise QuestionTooLongError(
            f"The question is too long (maximum {limit} characters)."
        )
    result = service.query(repo_id, body.question)
    return QueryResponse(
        answer=result.answer,
        sources=[SourceItem.model_validate(source) for source in result.sources],
    )
