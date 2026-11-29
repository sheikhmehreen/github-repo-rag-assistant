"""Uniform JSON error responses for the public API."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError

logger = logging.getLogger(__name__)
_API_CODE_ALIASES = {
    "INVALID_REPO_URL": "invalid_repo_url",
    "REPO_NOT_FOUND": "repo_not_found",
    "REPO_NOT_READY": "repo_not_ready",
    "RETRY_NOT_ALLOWED": "retry_not_allowed",
    "QUESTION_TOO_LONG": "question_too_long",
    "RATE_LIMITED": "rate_limited",
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, object] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse(
        status_code=status_code,
        content={"error": error},
        headers=headers,
    )


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    extra = {
        "event": "application_error",
        "error_code": exc.code,
        "status_code": exc.status_code,
        "path": request.url.path,
        "context": exc.context,
    }
    if exc.status_code >= 500:
        logger.error(exc.message, extra=extra, exc_info=exc)
    else:
        logger.warning(exc.message, extra=extra)
    code = (
        _API_CODE_ALIASES.get(exc.code, exc.code)
        if request.url.path.startswith("/api/")
        else exc.code
    )
    return error_response(exc.status_code, code, exc.message, headers=exc.headers)


async def handle_validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"] if part != "body"),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return error_response(
        422, "validation_error", "The request is invalid.", details=details
    )


async def handle_http_error(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    return error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled error on %s %s", request.method, request.url.path, exc_info=exc
    )
    return error_response(500, "internal_error", "Something went wrong on our side.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
