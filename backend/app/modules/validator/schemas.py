from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import AccountStatus, ApprovalStatus, MentorshipStatus, ProcessingStatus

ValidationState = Literal["NO_FLASHCARDS", "UNVALIDATED", "INSUFFICIENT", "VALIDATED"]


class ValidatorCitationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    page_number: int | None = None
    source_excerpt: str


class ValidatorFlashcardItem(BaseModel):
    id: UUID
    document_id: UUID
    question: str
    answer: str
    status: ApprovalStatus
    validated_by: UUID | None = None
    validated_by_name: str | None = None
    validated_at: datetime | None = None
    citations: list[ValidatorCitationItem] = []


class ValidatorDocumentSummary(BaseModel):
    id: UUID
    title: str
    filename: str
    status: ProcessingStatus
    page_count: int | None = None
    uploaded_at: datetime
    student_id: UUID
    student_name: str | None = None
    student_email: str | None = None
    managed_by_validator_id: UUID | None = None
    is_assigned_student: bool = False
    total_flashcards: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    draft_count: int = 0
    recommended_approved_count: int = 0
    validation_state: ValidationState
    policy_warning: str | None = None


class ValidatorDocumentDetail(ValidatorDocumentSummary):
    summary: str | None = None
    summary_citation: ValidatorCitationItem | None = None
    flashcards: list[ValidatorFlashcardItem] = []


class ValidatorStudentItem(BaseModel):
    id: UUID
    full_name: str | None = None
    email: str | None = None
    status: AccountStatus
    mentorship_status: MentorshipStatus | None = None
    document_count: int = 0
    unvalidated_documents_count: int = 0


class ValidatorDashboardOverview(BaseModel):
    total_documents: int
    unvalidated_documents: int
    insufficient_documents: int
    validated_documents: int
    pending_flashcards: int
    approved_flashcards: int
    rejected_flashcards: int
    assigned_students: int


class ValidatorRegenerateResponse(BaseModel):
    document_id: UUID
    job_id: str
    status: ProcessingStatus
