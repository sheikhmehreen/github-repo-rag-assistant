import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import query, repos
from app.api.deps import get_repo_service
from app.api.errors import register_error_handlers
from app.api.health import router as health_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.ingestion.wiring import warm_up_embeddings


def create_app() -> FastAPI:
    settings = get_settings()
    # Aligning log level intelligently based on T1.3 debug configuration status
    log_level = "DEBUG" if settings.debug else "INFO"
    configure_logging(log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        warm_up_embeddings()
        service = get_repo_service()
        recovery_tasks: set[asyncio.Task[None]] = set()
        application.state.recovery_tasks = recovery_tasks
        for repo_id in service.recover_interrupted():
            task = asyncio.create_task(
                asyncio.to_thread(service.run_ingestion, repo_id)
            )
            recovery_tasks.add(task)
            task.add_done_callback(recovery_tasks.discard)
        yield

    application = FastAPI(
        title=settings.app_name,
        description="Ask questions about public GitHub repositories.",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
    )
    register_error_handlers(application)
    application.include_router(health_router)
    application.include_router(repos.router)
    application.include_router(query.router)
    return application


app = create_app()
