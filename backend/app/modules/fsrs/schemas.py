from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import FsrsCardState, RecallRating, SessionStatus


class StartQuizRequest(BaseModel):
    document_id: UUID


class QuizSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    status: SessionStatus
    started_at: datetime
    ended_at: datetime | None


class QuizSavedReview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rating: RecallRating
    response_latency_ms: int
    time_spent_ms: int | None
    reviewed_at: datetime


class QuizSavedSkip(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time_spent_ms: int
    skipped_at: datetime


class QuizOpenSessionResponse(BaseModel):
    session: QuizSessionResponse
    total: int
    reviews: list[QuizSavedReview]
    skips: list[QuizSavedSkip]


class QuizCardResponse(BaseModel):
    flashcard_id: UUID
    question: str
    answer: str
    state: FsrsCardState
    due_at: datetime | None
    review_in_seconds: dict[RecallRating, int]
    status: str


class QuizNextCardResponse(BaseModel):
    card: QuizCardResponse | None
    warning: str | None = None
    warning_audience: str | None = None
    uses_unvalidated_flashcards: bool = False
    card_warning: str | None = None
    reviewed: int
    skipped: int
    total: int
    rating_counts: dict[RecallRating, int]
    thinking_time_ms: int
    time_spent_ms: int


class QuizProgressResponse(BaseModel):
    total_cards: int
    new_cards: int
    learning_cards: int
    learned_cards: int
    due_cards: int
    next_due_at: datetime | None
    approved_cards: int = 0
    page_count: int | None = None
    warning: str | None = None
    warning_audience: str | None = None
    uses_unvalidated_flashcards: bool = False


class QuizCardActionRequest(BaseModel):
    flashcard_id: UUID
    time_spent_ms: int = Field(ge=0, le=2**31 - 1, strict=True)


class QuizReviewRequest(QuizCardActionRequest):
    rating: RecallRating
    response_latency_ms: int = Field(ge=0, le=2**31 - 1, strict=True)
    expected_interval_seconds: int | None = Field(default=None, ge=0, strict=True)


class QuizReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    flashcard_id: UUID
    state: FsrsCardState
    due_at: datetime
