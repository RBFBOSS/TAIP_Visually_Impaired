from typing import Annotated, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .dependencies import get_document_service
from .document_service import (
    AiGenerationError,
    DocumentNotFoundError,
    DocumentService,
    PageSelectionError,
)
from .schemas import StudyMaterialResponse, DocumentResponse, DocumentDetailResponse
from app.models.enums import ProcessingStatus
from app.modules.doc_processing.helpers.exceptions import PdfExtractionError
from app.modules.pdf_upload.dependencies import CurrentUser, get_current_user

router = APIRouter(prefix="/documents", tags=["AI Generation"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=List[DocumentResponse])
def list_documents(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: DocumentService = Depends(get_document_service),
    document_status: Optional[ProcessingStatus] = Query(default=None, alias="status"),
):
    documents = service.list_student_documents(current_user.id, status=document_status)
    return [DocumentResponse.from_domain(document) for document in documents]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: DocumentService = Depends(get_document_service),
):
    try:
        if current_user.role != "admin":
            service.load_student_document(current_user.id, document_id)
        service.deleteDocument(document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: DocumentService = Depends(get_document_service),
):
    try:
        return DocumentDetailResponse.from_domain(
            service.load_student_document(current_user.id, document_id)
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{document_id}/process", response_model=DocumentDetailResponse)
def process_document(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: DocumentService = Depends(get_document_service),
):
    try:
        if current_user.role != "admin":
            service.load_student_document(current_user.id, document_id)
        return DocumentDetailResponse.from_domain(service.processDocument(document_id))
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PdfExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )

    
@router.post("/{document_id}/generate", response_model=StudyMaterialResponse)
def generate_study_material(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    fromPage: int = Query(default=1, ge=1),
    toPage: Optional[int] = Query(default=None, ge=1),
    service: DocumentService = Depends(get_document_service),
):
    try:
        if current_user.role != "admin":
            service.load_student_document(current_user.id, document_id)
        document = service.generateStudyMaterial(document_id, fromPage, toPage)
        return StudyMaterialResponse.from_domain(document)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PageSelectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    except AiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        )
