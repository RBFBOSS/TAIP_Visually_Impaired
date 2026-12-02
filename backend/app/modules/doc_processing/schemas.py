from datetime import datetime
from typing import List, Optional
from uuid import UUID

from dataclasses import asdict, is_dataclass

from pydantic import ConfigDict
from pydantic import BaseModel

from app.models.learning import Flashcard
from app.models.documents import Document
from app.models.enums import ProcessingStatus

class Citation(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    page_number: int
    source_excerpt: str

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


class FlashcardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    question: str
    answer: str
    citations: list[dict]

    @classmethod
    def from_domain(cls, flashcard: Flashcard) -> "FlashcardResponse":
        return cls(
            id=flashcard.id,
            document_id=flashcard.document_id,
            question=flashcard.question,
            answer=flashcard.answer,
            citations=[
                c.model_dump()
                if hasattr(c, "model_dump")
                else asdict(c)
                if is_dataclass(c)
                else {
                    "id": getattr(c, "id", None),
                    "page_number": getattr(c, "page_number", getattr(c, "pageNumber", None)),
                    "source_excerpt": getattr(c, "source_excerpt", getattr(c, "sourceExcerpt", None)),
                }
                for c in flashcard.citations
            ],
        )


class StudyMaterialResponse(BaseModel):
    document_id: UUID
    summary: str
    summary_citation: Optional[dict] = None
    flashcards: List[FlashcardResponse]

    @classmethod
    def from_domain(cls, document: Document) -> "StudyMaterialResponse":
        return cls(
            document_id=document.id,
            summary=document.summary or "",
            summary_citation=(
                document.summary_citation.model_dump()
                if document.summary_citation
                else None
            ),
            flashcards=[
                FlashcardResponse.from_domain(flashcard)
                for flashcard in document.flashcards
            ],
        )


class SummaryResponse(BaseModel):
    document_id: UUID
    summary: str
    summary_citation: Citation
