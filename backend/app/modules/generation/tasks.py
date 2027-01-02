import asyncio
import logging
import time
from typing import Any
from uuid import UUID

from app.core import metrics
from app.modules.generation.dependencies import build_generation_service

logger = logging.getLogger(__name__)


def _run_generation_sync(
    session_maker: Any,
    document_id: UUID,
    user_id: UUID,
    start_page: int | None,
    end_page: int | None,
    force_regenerate: bool,
    preserve_approved: bool = False,
) -> None:
    with session_maker() as session:
        service = build_generation_service(session)
        asyncio.run(
            service.generate_for_document(
                document_id=document_id,
                user_id=user_id,
                start_page=start_page,
                end_page=end_page,
                force_regenerate=force_regenerate,
                preserve_approved=preserve_approved,
            )
        )


async def generate_study_material_task(
    ctx: dict[str, Any],
    document_id: str,
    user_id: str,
    start_page: int | None = None,
    end_page: int | None = None,
    force_regenerate: bool = False,
    preserve_approved: bool = False,
) -> dict[str, Any]:
    """ARQ background job that delegates study-material generation to GenerationService."""
    job_id = ctx.get("job_id")
    session_maker = ctx["session_maker"]

    logger.info(
        "Running generate_study_material_task (job_id=%s, document_id=%s, user_id=%s, preserve_approved=%s)",
        job_id,
        document_id,
        user_id,
        preserve_approved,
    )

    started = time.perf_counter()
    try:
        await asyncio.to_thread(
            _run_generation_sync,
            session_maker,
            UUID(document_id),
            UUID(user_id),
            start_page,
            end_page,
            force_regenerate,
            preserve_approved,
        )
    except Exception:
        metrics.record_generation_job("failure", time.perf_counter() - started)
        raise
    metrics.record_generation_job("success", time.perf_counter() - started)

    redis = ctx.get("redis")
    if redis is not None:
        try:
            pattern = f"materials:doc:{document_id}:*"
            keys = [k async for k in redis.scan_iter(match=pattern)]
            if keys:
                await redis.delete(*keys)
        except Exception:
            logger.warning(
                "Could not invalidate materials cache for document %s after generation.",
                document_id,
                exc_info=True,
            )

    return {
        "status": "completed",
        "document_id": document_id,
    }