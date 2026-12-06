from typing import Any, List, Optional
from uuid import UUID

from dataclasses import asdict, is_dataclass

from pydantic import BaseModel, ConfigDict, Field

from app.models.documents import Document
from app.models.learning import Flashcard


class Citation(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    page_number: int
    source_excerpt: str


class FlashcardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    question: str
    answer: str
    citations: list[dict]
    status: str = "DRAFT"
    validated_by: UUID | None = None
    validated_at: Any | None = None

    @classmethod
    def from_domain(cls, flashcard: Flashcard | dict[str, Any]) -> "FlashcardResponse":
        if isinstance(flashcard, dict):
            raw_citations = flashcard.get("citations") or []
            return cls(
                id=flashcard["id"],
                document_id=flashcard["document_id"],
                question=flashcard["question"],
                answer=flashcard["answer"],
                status=getattr(flashcard.get("status"), "value", flashcard.get("status", "DRAFT")),
                validated_by=flashcard.get("validated_by"),
                validated_at=flashcard.get("validated_at"),
                citations=[
                    c
                    if isinstance(c, dict)
                    else {
                        "id": getattr(c, "id", None),
                        "page_number": getattr(c, "page_number", getattr(c, "pageNumber", None)),
                        "source_excerpt": getattr(c, "source_excerpt", getattr(c, "sourceExcerpt", None)),
                    }
                    for c in raw_citations
                ],
            )

        return cls(
            id=flashcard.id,
            document_id=flashcard.document_id,
            question=flashcard.question,
            answer=flashcard.answer,
            status=getattr(getattr(flashcard, "status", "DRAFT"), "value", getattr(flashcard, "status", "DRAFT")),
            validated_by=getattr(flashcard, "validated_by", None),
            validated_at=getattr(flashcard, "validated_at", None),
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
    summary_citation: Citation | None = None


class GenerationEnqueueRequest(BaseModel):
    from_page: int = Field(default=1, ge=1, alias="fromPage")
    to_page: Optional[int] = Field(default=None, ge=1, alias="toPage")
    force_regenerate: bool = Field(default=False, alias="forceRegenerate")


class FlashcardValidationRequest(BaseModel):
    status: str = Field(pattern="^(APPROVED|REJECTED)$")


class GenerationEnqueueResponse(BaseModel):
    document_id: UUID
    job_id: Optional[str] = None
    status: str
    start_page: int
    end_page: int
