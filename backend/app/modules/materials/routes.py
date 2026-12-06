from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.admin.auth import CurrentUser, get_current_user
from app.modules.generation.schemas import FlashcardResponse, FlashcardValidationRequest, SummaryResponse
from app.modules.materials.dependencies import get_materials_service
from app.modules.materials.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_service import MaterialsService
from app.models.enums import ApprovalStatus
from app.modules.materials.materials_service import FlashcardValidationForbiddenError, FlashcardValidationStatusError

from app.modules.materials.dependencies import _citation_to_dict

router = APIRouter(
    prefix="/materials",
    tags=["Study Materials"],
    dependencies=[Depends(get_current_user)],
)


def check_document_access(document_id: UUID, user: CurrentUser, db: Session):
    if user.role in ("admin", "validator"):
        return
    allowed = db.execute(
        text("""
            SELECT 1 FROM documents WHERE id = :document AND student_id = :user
        """),
        {"document": document_id, "user": user.id},
    ).scalar()
    if allowed is None:
        raise HTTPException(404, "Document not found")


@router.get("/summary/{document_id}", response_model=SummaryResponse)
async def get_summary(
    document_id: UUID,
    service: MaterialsService = Depends(get_materials_service),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_document_access(document_id, user, db)
    summary = await service.load_summary(document_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No summary has been generated for document {document_id}.",
        )
    summary_text, summary_citation = summary
    citation_dict = _citation_to_dict(summary_citation)
    return SummaryResponse(
        document_id=document_id,
        summary=summary_text,
        summary_citation=citation_dict,
    )


@router.get("/flashcards/{document_id}", response_model=List[FlashcardResponse])
async def get_flashcards(
    document_id: UUID,
    service: MaterialsService = Depends(get_materials_service),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_document_access(document_id, user, db)
    flashcards = await service.load_flashcards(document_id)
    return [
        FlashcardResponse.from_domain(flashcard)
        for flashcard in flashcards
    ]


@router.get("/flashcard/{flashcard_id}", response_model=FlashcardResponse)
async def get_flashcard(
    flashcard_id: UUID,
    service: MaterialsService = Depends(get_materials_service),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        flashcard = await service.load_flashcard(flashcard_id)
        if flashcard is None:
            raise HTTPException(404, "Flashcard not found")
        check_document_access(flashcard.document_id, user, db)
        return FlashcardResponse.from_domain(flashcard)
    except FlashcardNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.patch("/validation/documents/{document_id}/flashcards/{flashcard_id}", response_model=FlashcardResponse)
async def validate_flashcard(
    document_id: UUID,
    flashcard_id: UUID,
    body: FlashcardValidationRequest,
    service: MaterialsService = Depends(get_materials_service),
    user: CurrentUser = Depends(get_current_user),
):
    if user.role != "validator":
        raise HTTPException(status_code=403, detail="Only validators can validate flashcards.")
    try:
        flashcard = await service.validate_flashcard(
            document_id=document_id,
            flashcard_id=flashcard_id,
            status=ApprovalStatus(body.status),
            validator_id=user.id,
            validator_role=user.role,
        )
    except FlashcardValidationForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FlashcardValidationStatusError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FlashcardNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FlashcardResponse.from_domain(flashcard)
