from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.modules.doc_processing.schemas import SummaryResponse, FlashcardResponse
from app.modules.doc_processing.dependencies import get_materials_service
from app.modules.doc_processing.helpers.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_service import MaterialsService

from .dependencies import _citation_to_dict

router = APIRouter(prefix="/materials", tags=["Study Materials"])


@router.get("/summary/{document_id}", response_model=SummaryResponse)
def get_summary(
    document_id: UUID,
    service: MaterialsService = Depends(get_materials_service),
):
    summary = service.load_summary(document_id)
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No summary has been generated for document {document_id}.",
        )
    summary_text, summary_citation = summary
    return SummaryResponse(
        document_id=document_id,
        summary=summary_text,
        summary_citation=_citation_to_dict(summary_citation)
    )


@router.get("/flashcards/{document_id}", response_model=List[FlashcardResponse])
def get_flashcards(
    document_id: UUID,
    service: MaterialsService = Depends(get_materials_service),
):
    return [
        FlashcardResponse.from_domain(flashcard)
        for flashcard in service.load_flashcards(document_id)
    ]


@router.get("/flashcard/{flashcardId}", response_model=FlashcardResponse)
def get_flashcard(
    flashcardId: UUID,
    service: MaterialsService = Depends(get_materials_service),
):
    try:
        return FlashcardResponse.from_domain(service.loadFlashcard(flashcardId))
    except FlashcardNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))