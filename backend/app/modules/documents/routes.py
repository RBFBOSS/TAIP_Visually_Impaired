import logging
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status

from app.models.enums import ProcessingStatus
from app.modules.documents.dependencies import (
    CurrentUser,
    get_current_user,
    get_document_service,
    get_upload_service,
    validate_pdf_upload,
)
from app.modules.documents.document_service import DocumentService
from app.modules.documents.exceptions import (
    FileTooLargeError,
    InvalidPdfError,
    MetadataPersistenceError,
    PdfExtractionError,
    StorageUploadError,
)
from app.modules.generation.exceptions import DocumentNotFoundError
from app.modules.documents.schemas import (
    DocumentDetailResponse,
    DocumentStatusResponse,
    DocumentSummaryResponse,
    DocumentUploadResponse,
)
from app.modules.documents.upload_service import DocumentUploadService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_pdf_document(
    file: Annotated[UploadFile, Depends(validate_pdf_upload)],
    title: Annotated[str, Form(..., min_length=1, max_length=255)],
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentUploadService, Depends(get_upload_service)],
) -> DocumentUploadResponse:
    try:
        result = await service.upload_pdf(
            file=file,
            title=title,
            student_id=current_user.id,
        )
    except InvalidPdfError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)
        ) from exc
    except MetadataPersistenceError as exc:
        logger.exception("Document metadata persistence failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save document metadata",
        ) from exc
    except StorageUploadError as exc:
        logger.exception("Supabase Storage upload failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to store PDF in Supabase Storage",
        ) from exc

    return DocumentUploadResponse(
        id=result.document_id,
        student_id=result.student_id,
        title=result.title,
        original_filename=result.filename,
        storage_path=result.storage_path,
        size_bytes=result.size_bytes,
        page_count=result.page_count,
        status=result.status.value
        if hasattr(result.status, "value")
        else str(result.status),
        download_url=result.download_url,
        uploaded_at=result.uploaded_at,
    )


@router.get(
    "",
    response_model=list[DocumentSummaryResponse],
)
async def list_documents(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    status_filter: Annotated[Optional[ProcessingStatus], Query(alias="status")] = None,
) -> list[DocumentSummaryResponse]:
    documents = service.list_student_documents(
        student_id=current_user.id,
        status=status_filter,
    )
    return [DocumentSummaryResponse.model_validate(doc) for doc in documents]


@router.get("/{document_id}/file-url")
async def get_document_file_url(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> dict[str, str]:
    try:
        url = await service.get_file_url(
            student_id=current_user.id,
            document_id=document_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageUploadError as exc:
        logger.exception("Failed to create signed URL for document %s: %s", document_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to generate PDF file URL",
        ) from exc

    if not url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File URL is not available for this document.",
        )

    return {"url": url}

@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
)
async def get_document(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentDetailResponse:
    try:
        document = service.load_student_document(
            student_id=current_user.id,
            document_id=document_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return DocumentDetailResponse.model_validate(document)


@router.get("/{document_id}/text")
async def get_document_text(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> dict[str, str]:
    try:
        document = service.load_student_document(
            student_id=current_user.id,
            document_id=document_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    return {"text": document.text or ""}


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusResponse,
)
async def get_document_status(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentStatusResponse:
    try:
        document = service.load_student_document(
            student_id=current_user.id,
            document_id=document_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc

    status_value = (
        document.status.value
        if hasattr(document.status, "value")
        else str(document.status)
    )
    return DocumentStatusResponse(
        document_id=document.id,
        status=status_value,
        error_message=getattr(document, "error_message", None),
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: UUID,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> None:
    try:
        document = service.load_student_document(
            student_id=current_user.id,
            document_id=document_id,
        )
        service.delete_document(document.id)
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except (MetadataPersistenceError, PdfExtractionError) as exc:
        logger.exception("Failed to delete document %s: %s", document_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document",
        ) from exc