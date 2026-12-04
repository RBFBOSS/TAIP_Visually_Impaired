from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.core.jobs import JobQueue
from app.models.enums import ProcessingStatus
from app.modules.documents.dependencies import CurrentUser, get_current_user
from app.modules.documents.document_service import DocumentService
from app.modules.generation.exceptions import DocumentNotFoundError
from app.modules.generation.dependencies import get_document_service
from app.modules.generation.exceptions import PageSelectionError
from app.modules.generation.schemas import GenerationEnqueueResponse

router = APIRouter(
    prefix="/documents",
    tags=["AI Generation"],
    dependencies=[Depends(get_current_user)],
)


def _get_job_queue(request: Request) -> JobQueue:
    queue: JobQueue | None = getattr(request.app.state, "job_queue", None)
    if queue is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Job queue is unavailable.",
        )
    return queue


@router.post(
    "/{document_id}/generate",
    response_model=GenerationEnqueueResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def enqueue_study_material_generation(
    document_id: UUID,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    from_page: int = Query(default=1, ge=1, alias="fromPage"),
    to_page: Optional[int] = Query(default=None, ge=1, alias="toPage"),
    force_regenerate: bool = Query(default=False, alias="forceRegenerate"),
    doc_service: DocumentService = Depends(get_document_service),
    job_queue: JobQueue = Depends(_get_job_queue),
) -> GenerationEnqueueResponse:
    try:
        if current_user.role != "admin":
            document = doc_service.load_student_document(current_user.id, document_id)
        else:
            document = doc_service.load_document(document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    if not document.pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Document '{document.filename}' has no extracted text to generate from.",
        )

    page_count = len(document.pages)
    resolved_to_page = to_page if to_page is not None else page_count
    if resolved_to_page < from_page or from_page > page_count or resolved_to_page > page_count:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=PageSelectionError(
                f"Page range {from_page}-{resolved_to_page} is outside the document's {page_count} pages."
            ).args[0],
        )

    job_id = f"gen:{document.id}:{from_page}:{resolved_to_page}"
    await job_queue.enqueue(
        "generate_study_material_task",
        str(document.id),
        str(current_user.id),
        from_page,
        resolved_to_page,
        force_regenerate,
        job_id=job_id,
    )

    status_value = (
        ProcessingStatus.QUEUED.value
        if hasattr(ProcessingStatus.QUEUED, "value")
        else str(ProcessingStatus.QUEUED)
    )
    return GenerationEnqueueResponse(
        document_id=document.id,
        job_id=job_id,
        status=status_value,
        start_page=from_page,
        end_page=resolved_to_page,
    )