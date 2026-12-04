import asyncio
import logging
from typing import Any
from uuid import UUID

from app.modules.generation.dependencies import build_generation_service

logger = logging.getLogger(__name__)


def _run_generation_sync(
    session_maker: Any,
    document_id: UUID,
    user_id: UUID,
    start_page: int | None,
    end_page: int | None,
    force_regenerate: bool,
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
            )
        )


async def generate_study_material_task(
    ctx: dict[str, Any],
    document_id: str,
    user_id: str,
    start_page: int | None = None,
    end_page: int | None = None,
    force_regenerate: bool = False,
) -> dict[str, Any]:
    """ARQ background job that delegates study-material generation to GenerationService."""
    job_id = ctx.get("job_id")
    session_maker = ctx["session_maker"]

    logger.info(
        "Running generate_study_material_task (job_id=%s, document_id=%s, user_id=%s)",
        job_id,
        document_id,
        user_id,
    )

    await asyncio.to_thread(
        _run_generation_sync,
        session_maker,
        UUID(document_id),
        UUID(user_id),
        start_page,
        end_page,
        force_regenerate,
    )

    return {
        "status": "completed",
        "document_id": document_id,
    }