from collections import Counter
from collections.abc import Sequence, Set
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from fsrs import Card, Rating, Scheduler, State
from sqlalchemy import Select, and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.documents import Document
from app.models.enums import ApprovalStatus, FsrsCardState, RecallRating, SessionStatus
from app.models.learning import Flashcard
from app.models.reviews import FsrsState, ReviewLog, ReviewSession, ReviewSkip
from app.models.users import User

from .schemas import (
    QuizCardResponse,
    QuizNextCardResponse,
    QuizOpenSessionResponse,
    QuizProgressResponse,
    QuizSavedReview,
    QuizSavedSkip,
    QuizSessionResponse,
)

scheduler = Scheduler(enable_fuzzing=False)
RATINGS = {
    RecallRating.AGAIN: Rating.Again,
    RecallRating.HARD: Rating.Hard,
    RecallRating.GOOD: Rating.Good,
    RecallRating.EASY: Rating.Easy,
}
TO_FSRS_STATE = {
    FsrsCardState.LEARNING: State.Learning,
    FsrsCardState.REVIEW: State.Review,
    FsrsCardState.RELEARNING: State.Relearning,
}
FROM_FSRS_STATE = {value: key for key, value in TO_FSRS_STATE.items()}


class QuizNotFoundError(Exception):
    pass


class QuizConflictError(Exception):
    pass


class QuizIntervalsChangedError(QuizConflictError):
    def __init__(self, review_in_seconds: dict[RecallRating, int]) -> None:
        super().__init__("The review times changed while this card was open. Check the new times and try again.")
        self.review_in_seconds = review_in_seconds


def pick_next_card(
    cards: Sequence[tuple[Flashcard, FsrsState | None]],
    now: datetime,
    done_ids: Set[UUID],
    seed: UUID,
) -> tuple[Flashcard, FsrsState | None] | None:
    unseen = []
    soonest = None
    soonest_key = None
    for card, state in cards:
        if card.id in done_ids:
            continue
        if state is None or state.state == FsrsCardState.NEW or state.due_at is None:
            unseen.append((card, state))
        else:
            key = (state.due_at, card.id)
            if soonest_key is None or key < soonest_key:
                soonest = (card, state)
                soonest_key = key

    if soonest_key is not None and soonest_key[0] <= now:
        return soonest
    if unseen:
        return min(unseen, key=lambda pair: sha256(seed.bytes + pair[0].id.bytes).digest())
    return soonest


def _fsrs_card(flashcard_id: UUID, state: FsrsState | None, now: datetime) -> Card:
    if state is None or state.state == FsrsCardState.NEW:
        return Card(card_id=flashcard_id.int, due=now)
    return Card(
        card_id=flashcard_id.int,
        state=TO_FSRS_STATE[state.state],
        step=state.step,
        stability=state.stability,
        difficulty=state.difficulty,
        due=state.due_at,
        last_review=state.last_review,
    )


def review_intervals(flashcard_id: UUID, state: FsrsState | None, now: datetime) -> dict[RecallRating, int]:
    card = _fsrs_card(flashcard_id, state, now)
    return {
        rating: int((scheduler.review_card(card, fsrs_rating, review_datetime=now)[0].due - now).total_seconds())
        for rating, fsrs_rating in RATINGS.items()
    }


def apply_review(
    state: FsrsState, rating: RecallRating, now: datetime, *, expected_interval_seconds: int | None = None,
) -> None:
    card = _fsrs_card(state.flashcard_id, state, now)

    updated, _ = scheduler.review_card(card, RATINGS[rating], review_datetime=now)
    # FSRS can pick a different interval if another day has elapsed since the previous review.
    if expected_interval_seconds is not None and (updated.due - now).total_seconds() != expected_interval_seconds:
        raise QuizIntervalsChangedError(review_intervals(state.flashcard_id, state, now))

    if state.state == FsrsCardState.REVIEW and rating == RecallRating.AGAIN:
        state.lapses += 1
    state.repetitions += 1
    state.state = FROM_FSRS_STATE[updated.state]
    state.step = updated.step
    state.stability = updated.stability
    state.difficulty = updated.difficulty
    state.due_at = updated.due
    state.last_review = updated.last_review


def _eligible_cards(document_id: UUID) -> Select[tuple[Flashcard]]:
    approved_count = select(func.count()).select_from(Flashcard).where(
        Flashcard.document_id == document_id,
        Flashcard.status == ApprovalStatus.APPROVED,
    ).scalar_subquery()
    page_count = select(Document.page_count).where(Document.id == document_id).scalar_subquery()
    draft_is_needed = or_(
        approved_count == 0,
        and_(page_count.is_not(None), approved_count < page_count * 2),
    )
    return select(Flashcard).where(
        Flashcard.document_id == document_id,
        or_(
            Flashcard.status == ApprovalStatus.APPROVED,
            and_(draft_is_needed, Flashcard.status == ApprovalStatus.DRAFT),
        ),
    )


@dataclass(frozen=True)
class StudySetPolicy:
    statuses: tuple[ApprovalStatus, ...]
    uses_unvalidated_flashcards: bool
    warning: str | None
    warning_audience: str | None


def study_set_policy(approved_count: int, page_count: int | None) -> StudySetPolicy:
    if approved_count == 0:
        return StudySetPolicy(
            (ApprovalStatus.DRAFT,),
            True,
            "This document has no validated flashcards. You will be tested with a set of unvalidated flashcards.",
            "user",
        )
    threshold = (page_count or 0) * 2
    if page_count is not None and approved_count < threshold:
        return StudySetPolicy(
            (ApprovalStatus.APPROVED, ApprovalStatus.DRAFT),
            True,
            f"This document has {approved_count} validated flashcards; {threshold} are recommended for {page_count} pages.",
            "student",
        )
    return StudySetPolicy((ApprovalStatus.APPROVED,), False, None, None)


def _cards_with_state(user_id: UUID, document_id: UUID) -> Select[tuple[Flashcard, FsrsState]]:
    return _eligible_cards(document_id).add_columns(FsrsState).outerjoin(
        FsrsState,
        and_(FsrsState.flashcard_id == Flashcard.id, FsrsState.user_id == user_id),
    )


def _card_activity(session_id: UUID):
    reviewed = select(ReviewLog.id).where(
        ReviewLog.session_id == session_id, ReviewLog.flashcard_id == Flashcard.id,
    ).exists()
    skipped = select(ReviewSkip.id).where(
        ReviewSkip.session_id == session_id, ReviewSkip.flashcard_id == Flashcard.id,
    ).exists()
    return reviewed, skipped


class QuizService:
    def __init__(self, db: Session) -> None:
        self.db = db

    @contextmanager
    def _transaction(self):
        if self.db.in_transaction():
            with self.db.begin_nested():
                yield
            self.db.commit()
        else:
            with self.db.begin():
                yield

    def start_session(self, user_id: UUID, document_id: UUID) -> ReviewSession:
        with self._transaction():
            self._require_lesson(user_id, document_id)
            if self.db.scalar(_eligible_cards(document_id).with_only_columns(Flashcard.id).limit(1)) is None:
                raise QuizConflictError("No flashcards available for this lesson.")

            # Serialize starts without blocking the foreign key checks of an in-flight review.
            self.db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
            now = datetime.now(UTC)
            self.db.execute(
                update(ReviewSession)
                .where(
                    ReviewSession.user_id == user_id,
                    ReviewSession.document_id == document_id,
                    ReviewSession.status == SessionStatus.ACTIVE,
                )
                .values(status=SessionStatus.INTERRUPTED, ended_at=now)
            )
            session = ReviewSession(
                user_id=user_id,
                document_id=document_id,
                status=SessionStatus.ACTIVE,
                started_at=now,
            )
            self.db.add(session)
        return session

    def open_session(self, user_id: UUID, document_id: UUID) -> QuizOpenSessionResponse | None:
        self._require_lesson(user_id, document_id)
        session = self.db.scalar(
            select(ReviewSession)
            .where(
                ReviewSession.user_id == user_id,
                ReviewSession.document_id == document_id,
                ReviewSession.status == SessionStatus.ACTIVE,
            )
            .order_by(ReviewSession.started_at.desc(), ReviewSession.id.desc())
            .limit(1)
        )
        if session is None:
            return None
        eligible_ids = set(self.db.scalars(_eligible_cards(document_id).with_only_columns(Flashcard.id)))
        reviews, skips = self._activity(session.id, eligible_ids)
        if not 0 < len(reviews) + len(skips) < len(eligible_ids):
            return None
        return QuizOpenSessionResponse(
            session=QuizSessionResponse.model_validate(session),
            total=len(eligible_ids),
            reviews=[QuizSavedReview.model_validate(log) for log in reviews.values()],
            skips=[QuizSavedSkip.model_validate(skip) for skip in skips.values()],
        )

    def next_card(self, user_id: UUID, session_id: UUID) -> QuizNextCardResponse:
        session = self._session(user_id, session_id)
        if session.status == SessionStatus.INTERRUPTED:
            raise QuizConflictError("This quiz session is no longer active.")
        cards = [(card, state) for card, state in self.db.execute(_cards_with_state(user_id, session.document_id))]
        approved_count = self.db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.document_id == session.document_id,
            Flashcard.status == ApprovalStatus.APPROVED,
        )) or 0
        document = self.db.get(Document, session.document_id)
        policy = (
            study_set_policy(approved_count, document.page_count if document else None)
            if cards
            else StudySetPolicy((ApprovalStatus.APPROVED,), False, None, None)
        )
        reviews, skips = self._activity(session.id, {card.id for card, _ in cards})
        now = datetime.now(UTC)
        selected = (
            pick_next_card(cards, now, reviews.keys() | skips.keys(), session.id)
            if session.status == SessionStatus.ACTIVE else None
        )
        card_response = None
        if selected is not None:
            card, state = selected
            card_response = QuizCardResponse(
                flashcard_id=card.id,
                question=card.question,
                answer=card.answer,
                state=state.state if state is not None else FsrsCardState.NEW,
                due_at=state.due_at if state is not None else None,
                review_in_seconds=review_intervals(card.id, state, now),
                status=card.status,
            )
        return QuizNextCardResponse(
            card=card_response, reviewed=len(reviews), skipped=len(skips), total=len(cards),
            warning=policy.warning, warning_audience=policy.warning_audience,
            uses_unvalidated_flashcards=policy.uses_unvalidated_flashcards,
            card_warning=(
                "This flashcard has not been validated."
                if card_response is not None and card_response.status == ApprovalStatus.DRAFT
                else None
            ),
            rating_counts=dict(Counter(log.rating for log in reviews.values())),
            thinking_time_ms=sum(log.response_latency_ms for log in reviews.values()),
            time_spent_ms=(
                sum((log.time_spent_ms or 0) for log in reviews.values())
                + sum(skip.time_spent_ms for skip in skips.values())
            ),
        )

    def progress(self, user_id: UUID, document_id: UUID) -> QuizProgressResponse:
        self._require_lesson(user_id, document_id)
        new_card = or_(FsrsState.id.is_(None), FsrsState.state == FsrsCardState.NEW)
        stmt = _cards_with_state(user_id, document_id).with_only_columns(
            func.count().label("total_cards"),
            func.count().filter(new_card).label("new_cards"),
            func.count().filter(FsrsState.state.in_((FsrsCardState.LEARNING, FsrsCardState.RELEARNING))).label(
                "learning_cards"
            ),
            func.count().filter(FsrsState.state == FsrsCardState.REVIEW).label("learned_cards"),
            func.count().filter(~new_card, FsrsState.due_at <= datetime.now(UTC)).label("due_cards"),
            func.min(FsrsState.due_at).filter(~new_card).label("next_due_at"),
        )
        counts = dict(self.db.execute(stmt).mappings().one())
        approved_count = self.db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.document_id == document_id,
            Flashcard.status == ApprovalStatus.APPROVED,
        )) or 0
        page_count = self.db.scalar(select(Document.page_count).where(Document.id == document_id))
        if counts["total_cards"] > 0:
            policy = study_set_policy(approved_count, page_count)
        else:
            policy = StudySetPolicy((ApprovalStatus.APPROVED,), False, None, None)
        return QuizProgressResponse(
            **counts,
            approved_cards=approved_count,
            page_count=page_count,
            warning=policy.warning,
            warning_audience=policy.warning_audience,
            uses_unvalidated_flashcards=policy.uses_unvalidated_flashcards,
        )

    def submit_review(
        self,
        user_id: UUID,
        session_id: UUID,
        flashcard_id: UUID,
        rating: RecallRating,
        response_latency_ms: int,
        time_spent_ms: int,
        *,
        expected_interval_seconds: int | None = None,
    ) -> FsrsState:
        with self._transaction():
            session = self._lock_pending_card(user_id, session_id, flashcard_id)
            state = self.db.scalar(
                select(FsrsState).where(FsrsState.user_id == user_id, FsrsState.flashcard_id == flashcard_id)
            )
            if state is None:
                state = FsrsState(
                    user_id=user_id,
                    flashcard_id=flashcard_id,
                    state=FsrsCardState.NEW,
                    repetitions=0,
                    lapses=0,
                )
                self.db.add(state)

            now = datetime.now(UTC)
            apply_review(state, rating, now, expected_interval_seconds=expected_interval_seconds)
            self.db.add(
                ReviewLog(
                    session_id=session_id,
                    flashcard_id=flashcard_id,
                    rating=rating,
                    response_latency_ms=response_latency_ms,
                    time_spent_ms=time_spent_ms,
                    reviewed_at=now,
                )
            )
            self._complete_if_done(session, now)
        return state

    def skip_card(self, user_id: UUID, session_id: UUID, flashcard_id: UUID, time_spent_ms: int) -> ReviewSkip:
        with self._transaction():
            session = self._lock_pending_card(user_id, session_id, flashcard_id)
            now = datetime.now(UTC)
            skip = ReviewSkip(
                session_id=session_id, flashcard_id=flashcard_id, time_spent_ms=time_spent_ms, skipped_at=now,
            )
            self.db.add(skip)
            self._complete_if_done(session, now)
        return skip

    def _complete_if_done(self, session: ReviewSession, now: datetime) -> None:
        self.db.flush()
        reviewed, skipped = _card_activity(session.id)
        remaining = _eligible_cards(session.document_id).where(~reviewed, ~skipped)
        if not self.db.scalar(select(remaining.exists())):
            session.status = SessionStatus.COMPLETED
            session.ended_at = now

    def _lock_pending_card(self, user_id: UUID, session_id: UUID, flashcard_id: UUID) -> ReviewSession:
        session = self._session(user_id, session_id, lock=True)
        if session.status != SessionStatus.ACTIVE:
            raise QuizConflictError("This quiz session is no longer active.")
        reviewed, skipped = _card_activity(session_id)
        activity = self.db.execute(
            _eligible_cards(session.document_id)
            .with_only_columns(Flashcard.id, reviewed, skipped)
            .where(Flashcard.id == flashcard_id)
        ).one_or_none()
        if activity is None:
            raise QuizNotFoundError("Flashcard not found in this quiz.")
        _, was_reviewed, was_skipped = activity
        if was_reviewed:
            raise QuizConflictError("This card has already been reviewed in this quiz.")
        if was_skipped:
            raise QuizConflictError("This card has already been skipped in this quiz.")
        return session

    def _activity(
        self, session_id: UUID, eligible_ids: set[UUID],
    ) -> tuple[dict[UUID, ReviewLog], dict[UUID, ReviewSkip]]:
        reviews = {
            log.flashcard_id: log for log in self.db.scalars(
                select(ReviewLog).where(ReviewLog.session_id == session_id).order_by(ReviewLog.reviewed_at, ReviewLog.id)
            )
            if log.flashcard_id in eligible_ids
        }
        skips = {
            skip.flashcard_id: skip for skip in self.db.scalars(
                select(ReviewSkip).where(ReviewSkip.session_id == session_id).order_by(ReviewSkip.skipped_at, ReviewSkip.id)
            )
            if skip.flashcard_id in eligible_ids and skip.flashcard_id not in reviews
        }
        return reviews, skips

    def _require_lesson(self, user_id: UUID, document_id: UUID) -> None:
        if self.db.scalar(
            select(Document.id).where(Document.id == document_id, Document.student_id == user_id)
        ) is None:
            raise QuizNotFoundError("Lesson not found.")

    def _session(self, user_id: UUID, session_id: UUID, *, lock: bool = False) -> ReviewSession:
        stmt = select(ReviewSession).where(ReviewSession.id == session_id, ReviewSession.user_id == user_id)
        session = self.db.scalar(stmt.with_for_update() if lock else stmt)
        if session is None:
            raise QuizNotFoundError("Quiz session not found.")
        return session
