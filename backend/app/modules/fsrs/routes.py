from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.pdf_upload.dependencies import CurrentUser, get_current_user

from .quiz_service import QuizConflictError, QuizIntervalsChangedError, QuizNotFoundError, QuizService
from .schemas import (
    QuizCardActionRequest,
    QuizNextCardResponse,
    QuizOpenSessionResponse,
    QuizProgressResponse,
    QuizReviewRequest,
    QuizReviewResponse,
    QuizSavedSkip,
    QuizSessionResponse,
    StartQuizRequest,
)

router = APIRouter(prefix="/quiz", tags=["Quiz"])


def get_quiz_service(db: Annotated[Session, Depends(get_db)]) -> QuizService:
    return QuizService(db)


Student = Annotated[CurrentUser, Depends(get_current_user)]
Service = Annotated[QuizService, Depends(get_quiz_service)]


def _http_error(exc: QuizNotFoundError | QuizConflictError) -> HTTPException:
    code = status.HTTP_404_NOT_FOUND if isinstance(exc, QuizNotFoundError) else status.HTTP_409_CONFLICT
    return HTTPException(status_code=code, detail=str(exc))


@router.post("/sessions", response_model=QuizSessionResponse, status_code=status.HTTP_201_CREATED)
def start_quiz(body: StartQuizRequest, student: Student, service: Service):
    try:
        return service.start_session(student.id, body.document_id)
    except (QuizNotFoundError, QuizConflictError) as exc:
        raise _http_error(exc) from exc


@router.get("/documents/{document_id}/progress", response_model=QuizProgressResponse)
def quiz_progress(document_id: UUID, student: Student, service: Service):
    try:
        return service.progress(student.id, document_id)
    except QuizNotFoundError as exc:
        raise _http_error(exc) from exc


@router.get("/documents/{document_id}/open-session", response_model=QuizOpenSessionResponse | None)
def open_quiz(document_id: UUID, student: Student, service: Service):
    try:
        return service.open_session(student.id, document_id)
    except QuizNotFoundError as exc:
        raise _http_error(exc) from exc


@router.get("/sessions/{session_id}/next-card", response_model=QuizNextCardResponse)
def next_quiz_card(session_id: UUID, student: Student, service: Service):
    try:
        return service.next_card(student.id, session_id)
    except (QuizNotFoundError, QuizConflictError) as exc:
        raise _http_error(exc) from exc


@router.post(
    "/sessions/{session_id}/reviews",
    response_model=QuizReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def review_quiz_card(session_id: UUID, body: QuizReviewRequest, student: Student, service: Service):
    try:
        return service.submit_review(
            student.id, session_id, body.flashcard_id, body.rating, body.response_latency_ms,
            body.time_spent_ms,
            expected_interval_seconds=body.expected_interval_seconds,
        )
    except QuizIntervalsChangedError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "review_in_seconds": exc.review_in_seconds},
        ) from exc
    except (QuizNotFoundError, QuizConflictError) as exc:
        raise _http_error(exc) from exc


@router.post("/sessions/{session_id}/skips", response_model=QuizSavedSkip, status_code=status.HTTP_201_CREATED)
def skip_quiz_card(session_id: UUID, body: QuizCardActionRequest, student: Student, service: Service):
    try:
        return service.skip_card(student.id, session_id, body.flashcard_id, body.time_spent_ms)
    except (QuizNotFoundError, QuizConflictError) as exc:
        raise _http_error(exc) from exc
