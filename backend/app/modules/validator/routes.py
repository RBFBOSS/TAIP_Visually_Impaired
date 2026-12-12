from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.enums import ApprovalStatus, ProcessingStatus
from app.modules.admin.auth import CurrentUser, get_current_user
from app.modules.generation.schemas import FlashcardResponse, FlashcardValidationRequest
from app.modules.materials.dependencies import get_materials_service
from app.modules.materials.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_service import (
    FlashcardValidationForbiddenError,
    FlashcardValidationStatusError,
    MaterialsService,
    RegenerationNotEligibleError,
    RegenerationUnavailableError,
)
from app.modules.validator.schemas import (
    ValidatorDashboardOverview,
    ValidatorDocumentDetail,
    ValidatorDocumentSummary,
    ValidatorRegenerateResponse,
    ValidatorStudentItem,
)
from app.modules.validator.service import (
    ValidatorConflictError,
    ValidatorNotFoundError,
    ValidatorService,
)


def require_validator(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "validator":
        raise HTTPException(status_code=403, detail="Only validators can access validator endpoints.")
    return user


router = APIRouter(
    prefix="/validator",
    tags=["Validator"],
    dependencies=[Depends(require_validator)],
)


def get_validator_service(db: Session = Depends(get_db)) -> ValidatorService:
    return ValidatorService(db)


@router.get("/overview", response_model=ValidatorDashboardOverview)
def get_overview(
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    return service.get_overview(validator.id)


@router.get("/documents", response_model=list[ValidatorDocumentSummary])
def list_documents(
    assigned_only: bool = Query(default=False),
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    return service.list_documents(validator.id, assigned_only=assigned_only)


@router.get("/documents/{document_id}", response_model=ValidatorDocumentDetail)
def get_document_detail(
    document_id: UUID,
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    try:
        return service.get_document_detail(validator.id, document_id)
    except ValidatorNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch(
    "/documents/{document_id}/flashcards/{flashcard_id}",
    response_model=FlashcardResponse,
)
async def validate_document_flashcard(
    document_id: UUID,
    flashcard_id: UUID,
    body: FlashcardValidationRequest,
    validator: CurrentUser = Depends(require_validator),
    materials_service: MaterialsService = Depends(get_materials_service),
):
    try:
        flashcard = await materials_service.validate_flashcard(
            document_id=document_id,
            flashcard_id=flashcard_id,
            status=ApprovalStatus(body.status),
            validator_id=validator.id,
            validator_role=validator.role,
        )
    except FlashcardValidationForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FlashcardValidationStatusError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FlashcardNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FlashcardResponse.from_domain(flashcard)


@router.post(
    "/documents/{document_id}/regenerate",
    response_model=ValidatorRegenerateResponse,
    status_code=202,
)
async def regenerate_document_flashcards(
    document_id: UUID,
    request: Request,
    validator: CurrentUser = Depends(require_validator),
    materials_service: MaterialsService = Depends(get_materials_service),
):
    job_queue = getattr(request.app.state, "job_queue", None)
    try:
        job_id = await materials_service.request_regeneration(
            document_id=document_id,
            triggered_by_user_id=validator.id,
            job_queue=job_queue,
        )
    except RegenerationNotEligibleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RegenerationUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ValidatorRegenerateResponse(
        document_id=document_id,
        job_id=job_id,
        status=ProcessingStatus.QUEUED,
    )


@router.get("/students", response_model=list[ValidatorStudentItem])
def list_students(
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    return service.list_students(validator.id)


@router.post("/students/{student_id}/assign", response_model=ValidatorStudentItem)
def assign_student(
    student_id: UUID,
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    try:
        return service.assign_student(validator.id, student_id)
    except ValidatorNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidatorConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/students/{student_id}/assign", status_code=204)
def unassign_student(
    student_id: UUID,
    validator: CurrentUser = Depends(require_validator),
    service: ValidatorService = Depends(get_validator_service),
):
    try:
        service.unassign_student(validator.id, student_id)
    except ValidatorNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
