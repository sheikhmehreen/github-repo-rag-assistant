"""FastAPI dependency providers."""

from functools import lru_cache

from app.services.adapters import build_repo_service
from app.services.repo_service import RepoService


@lru_cache
def get_repo_service() -> RepoService:
    return build_repo_service()
