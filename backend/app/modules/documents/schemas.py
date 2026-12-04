from datetime import datetime
from uuid import UUID
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.enums import ProcessingStatus
from app.models.documents import Document


class DocumentUploadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    title: str
    original_filename: str
    storage_path: str
    size_bytes: int
    page_count: int
    status: str
    uploaded_at: datetime
    download_url: str | None = None
    text: str | None = ""


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    filename: str
    status: ProcessingStatus
    uploaded_at: datetime
    page_count: Optional[int] = None

    @classmethod
    def from_domain(cls, document: Document) -> "DocumentResponse":
        return cls(
            id=document.id,
            title=document.title,
            filename=document.filename,
            status=document.status,
            uploaded_at=document.uploaded_at,
            page_count=document.page_count,
        )
    

class DocumentDetailResponse(DocumentResponse):
    preview: Optional[str]

    @classmethod
    def from_domain(cls, document: Document) -> "DocumentDetailResponse":
        base = DocumentResponse.from_domain(document).model_dump()
        return cls(
            **base,
            preview=document.text[:30] if document.text is not None else None,
        )


class DocumentUploadResponse(BaseModel):
    id: UUID
    student_id: UUID
    title: str
    original_filename: str
    storage_path: str
    size_bytes: int
    page_count: int
    status: str
    download_url: Optional[str] = None
    uploaded_at: datetime


class DocumentSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    title: str
    filename: str
    size_bytes: int
    page_count: int
    status: str
    uploaded_at: datetime


class DocumentDetailResponse(DocumentSummaryResponse):
    model_config = ConfigDict(from_attributes=True)

    storage_path: str
    content_type: str
    sha256: str
    text: Optional[str] = None
    error_message: Optional[str] = None


class DocumentStatusResponse(BaseModel):
    document_id: UUID
    status: str
    error_message: Optional[str] = None