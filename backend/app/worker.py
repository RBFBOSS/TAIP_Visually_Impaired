import logging
from typing import Any

from app.core.config import settings
from app.core.redis import get_redis_settings
from app.database.session import SessionLocal
from app.modules.generation.tasks import generate_study_material_task

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    """Initialize shared resources when the ARQ worker starts."""
    logger.info("Starting ARQ worker...")
    ctx["session_maker"] = SessionLocal


async def shutdown(ctx: dict[str, Any]) -> None:
    """Clean up resources when the ARQ worker shuts down."""
    logger.info("Shutting down ARQ worker...")


class WorkerSettings:
    """ARQ worker configuration invoked via `arq app.worker.WorkerSettings`."""

    functions = [generate_study_material_task]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = get_redis_settings()

    max_jobs = settings.ARQ_MAX_JOBS
    job_timeout = settings.ARQ_JOB_TIMEOUT
    max_tries = settings.ARQ_MAX_TRIES
    keep_result = settings.ARQ_KEEP_RESULT