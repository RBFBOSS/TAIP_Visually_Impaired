from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.app import app
from app.database.connection import engine
from app.database.session import get_db
from app.models import Document, Flashcard, FsrsState, ReviewLog, ReviewSession, ReviewSkip
from app.models.enums import ApprovalStatus, FsrsCardState, ProcessingStatus, RecallRating, SessionStatus
from app.modules.fsrs import quiz_service
from app.modules.fsrs.quiz_service import apply_review
from app.modules.documents.dependencies import CurrentUser, get_current_user


@dataclass
class QuizData:
    student_id: UUID
    other_student_id: UUID
    lesson: Document
    other_lesson: Document
    rejected_lesson: Document
    draft: Flashcard
    approved: Flashcard
    rejected: Flashcard
    other_card: Flashcard


def db_session(connection):
    return Session(connection, autoflush=False, expire_on_commit=False, join_transaction_mode="create_savepoint")


@pytest.fixture
def connection():
    try:
        db_connection = engine.connect()
    except OperationalError:
        pytest.skip("Local PostgreSQL is unavailable")
    with db_connection:
        transaction = db_connection.begin()
        try:
            yield db_connection
        finally:
            transaction.rollback()


@pytest.fixture
def data(connection):
    with db_session(connection) as db, db.begin():
        student_id = db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id")).scalar_one()
        other_student_id = db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id")).scalar_one()
        lesson = Document(student_id=student_id, filename="Quiz.pdf", status=ProcessingStatus.COMPLETED, page_count=2)
        other = Document(student_id=other_student_id, filename="Other quiz.pdf")
        rejected_only = Document(student_id=student_id, filename="Rejected cards.pdf")
        db.add_all([lesson, other, rejected_only])
        db.flush()

        def card(document, status):
            return Flashcard(document_id=document.id, question="Question?", answer="Answer.", status=status)

        draft = card(lesson, ApprovalStatus.DRAFT)
        approved = card(lesson, ApprovalStatus.APPROVED)
        rejected = card(lesson, ApprovalStatus.REJECTED)
        other_card = card(other, ApprovalStatus.DRAFT)
        db.add_all([draft, approved, rejected, other_card, card(rejected_only, ApprovalStatus.REJECTED)])

    return QuizData(student_id, other_student_id, lesson, other, rejected_only, draft, approved, rejected, other_card)


@pytest.fixture
def client(connection, data):
    def override_db():
        with db_session(connection) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(data.student_id, "student")
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        app.dependency_overrides.pop(get_db)
        app.dependency_overrides.pop(get_current_user)


def start_quiz(client, document_id):
    response = client.post("/quiz/sessions", json={"document_id": str(document_id)})
    assert response.status_code == 201, response.text
    return response.json()


def review(client, path, flashcard_id, rating="GOOD", latency=1375, *, interval=None, time_spent=2500):
    payload = {
        "flashcard_id": str(flashcard_id), "rating": rating,
        "response_latency_ms": latency, "time_spent_ms": time_spent,
    }
    if interval is not None:
        payload["expected_interval_seconds"] = interval
    return client.post(f"{path}/reviews", json=payload)


def skip(client, path, flashcard_id, time_spent=1500):
    return client.post(f"{path}/skips", json={"flashcard_id": str(flashcard_id), "time_spent_ms": time_spent})


def scheduled_state(student_id, flashcard_id, reviewed_at):
    state = FsrsState(
        user_id=student_id, flashcard_id=flashcard_id, state=FsrsCardState.NEW, repetitions=0, lapses=0,
    )
    apply_review(state, RecallRating.EASY, reviewed_at)
    return state


def test_quiz_persists_each_review_and_completes_without_repeats(client, connection, data):
    session = start_quiz(client, data.lesson.id)
    assert session["status"] == "ACTIVE"
    assert session["document_id"] == str(data.lesson.id)
    assert session["ended_at"] is None
    path = f"/quiz/sessions/{session['id']}"

    response = client.get(f"{path}/next-card")
    assert response.status_code == 200
    first = response.json()
    card = first["card"]
    assert (first["reviewed"], first["skipped"], first["total"]) == (0, 0, 2)
    first_id = card["flashcard_id"]
    assert first_id in {str(data.draft.id), str(data.approved.id)}
    assert card["question"] == "Question?"
    assert card["answer"] == "Answer."
    assert card["state"] == "NEW"
    assert card["due_at"] is None
    assert card["review_in_seconds"] == {"AGAIN": 60, "HARD": 330, "GOOD": 600, "EASY": 691200}

    saved = review(client, path, first_id, interval=card["review_in_seconds"]["GOOD"])
    assert saved.status_code == 201, saved.text
    assert saved.json()["state"] == "LEARNING"
    with db_session(connection) as db:
        log = db.scalars(select(ReviewLog).where(ReviewLog.session_id == UUID(session["id"]))).one()
        state = db.scalars(
            select(FsrsState).where(FsrsState.user_id == data.student_id, FsrsState.flashcard_id == UUID(first_id))
        ).one()
        assert log.flashcard_id == UUID(first_id)
        assert log.rating == RecallRating.GOOD
        assert log.response_latency_ms == 1375
        assert log.time_spent_ms == 2500
        assert state.step == 1
        assert state.repetitions == 1
        assert state.last_review == log.reviewed_at
        assert state.due_at == log.reviewed_at + timedelta(minutes=10)
        assert datetime.fromisoformat(saved.json()["due_at"]) == state.due_at

    second = client.get(f"{path}/next-card").json()
    assert (second["reviewed"], second["skipped"], second["total"]) == (1, 0, 2)
    second_id = second["card"]["flashcard_id"]
    assert {first_id, second_id} == {str(data.draft.id), str(data.approved.id)}
    assert review(client, path, first_id).status_code == 409
    assert skip(client, path, first_id).status_code == 409
    assert review(client, path, second_id, "EASY").status_code == 201
    assert client.get(f"{path}/next-card").json() == {
        "card": None, "reviewed": 2, "skipped": 0, "total": 2,
        "warning": "This document has 1 validated flashcards; 4 are recommended for 2 pages.",
        "warning_audience": "student",
        "uses_unvalidated_flashcards": True,
        "card_warning": None,
        "rating_counts": {"GOOD": 1, "EASY": 1}, "thinking_time_ms": 2750, "time_spent_ms": 5000,
    }
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").json() is None
    assert review(client, path, first_id).status_code == 409
    assert skip(client, path, second_id).status_code == 409
    assert client.post(f"{path}/end").status_code == 404
    with db_session(connection) as db:
        finished = db.get(ReviewSession, UUID(session["id"]))
        assert finished.status == SessionStatus.COMPLETED
        assert finished.ended_at >= finished.started_at
        state = db.scalars(
            select(FsrsState).where(FsrsState.user_id == data.student_id, FsrsState.flashcard_id == UUID(first_id))
        ).one()
        assert state.step == 1
        assert state.repetitions == 1
        assert len(db.scalars(select(ReviewLog).where(ReviewLog.session_id == UUID(session["id"]))).all()) == 2


def test_skipping_does_not_grade_or_remove_a_card_from_the_next_quiz(client, connection, data):
    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    skipped = client.get(f"{path}/next-card").json()["card"]["flashcard_id"]
    saved = skip(client, path, skipped, 1250)
    assert saved.status_code == 201
    assert skip(client, path, skipped).status_code == 409
    assert review(client, path, skipped).status_code == 409
    next_response = client.get(f"{path}/next-card")
    assert next_response.status_code == 200
    next_data = next_response.json()
    rated = next_data["card"]["flashcard_id"]
    assert rated != skipped
    assert (next_data["reviewed"], next_data["skipped"], next_data["total"]) == (0, 1, 2)

    assert review(client, path, rated, "EASY").status_code == 201
    assert client.get(f"{path}/next-card").json() == {
        "card": None, "reviewed": 1, "skipped": 1, "total": 2,
        "warning": "This document has 1 validated flashcards; 4 are recommended for 2 pages.",
        "warning_audience": "student",
        "uses_unvalidated_flashcards": True,
        "card_warning": None,
        "rating_counts": {"EASY": 1}, "thinking_time_ms": 1375, "time_spent_ms": 3750,
    }
    with db_session(connection) as db:
        record = db.scalars(select(ReviewSkip).where(ReviewSkip.session_id == UUID(session["id"]))).one()
        assert record.flashcard_id == UUID(skipped)
        assert record.time_spent_ms == saved.json()["time_spent_ms"] == 1250
        assert record.skipped_at == datetime.fromisoformat(saved.json()["skipped_at"])
        assert db.scalars(
            select(ReviewLog.flashcard_id).where(ReviewLog.session_id == UUID(session["id"]))
        ).all() == [UUID(rated)]
        assert db.scalars(
            select(FsrsState.flashcard_id).where(FsrsState.user_id == data.student_id)
        ).all() == [UUID(rated)]

    second = start_quiz(client, data.lesson.id)
    assert client.get(f"/quiz/sessions/{second['id']}/next-card").json()["card"]["flashcard_id"] == skipped


def test_last_skip_completes_an_all_skipped_quiz(client, connection, data):
    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    assert skip(client, path, data.approved.id, 2000).status_code == 201
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").json()["reviews"] == []
    last = skip(client, path, data.draft.id, 3500)
    assert last.status_code == 201
    assert client.get(f"{path}/next-card").json() == {
        "card": None, "reviewed": 0, "skipped": 2, "total": 2,
        "warning": "This document has 1 validated flashcards; 4 are recommended for 2 pages.",
        "warning_audience": "student",
        "uses_unvalidated_flashcards": True,
        "card_warning": None,
        "rating_counts": {}, "thinking_time_ms": 0, "time_spent_ms": 5500,
    }
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").json() is None
    assert skip(client, path, data.draft.id).status_code == 409
    assert review(client, path, data.approved.id).status_code == 409
    with db_session(connection) as db:
        finished = db.get(ReviewSession, UUID(session["id"]))
        assert finished.status == SessionStatus.COMPLETED
        assert finished.ended_at == datetime.fromisoformat(last.json()["skipped_at"])
        assert db.scalars(select(FsrsState).where(FsrsState.user_id == data.student_id)).all() == []


def test_open_quiz_restores_activity_and_next_card_for_a_new_client(client, connection, data):
    with db_session(connection) as db, db.begin():
        db.add_all([
            Flashcard(document_id=data.lesson.id, question=f"Question {i}?", answer=f"Answer {i}.")
            for i in range(3, 5)
        ])
    open_path = f"/quiz/documents/{data.lesson.id}/open-session"
    assert client.get(open_path).status_code == 200
    assert client.get(open_path).json() is None
    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    assert client.get(open_path).json() is None
    first = client.get(f"{path}/next-card").json()["card"]
    assert review(client, path, first["flashcard_id"], "HARD", latency=3250, time_spent=4100).status_code == 201
    second = client.get(f"{path}/next-card").json()["card"]
    saved = skip(client, path, second["flashcard_id"], 1730)
    assert saved.status_code == 201
    before = client.get(f"{path}/next-card").json()
    assert before["card"]["flashcard_id"] not in {first["flashcard_id"], second["flashcard_id"]}
    assert (before["reviewed"], before["skipped"], before["total"]) == (1, 1, 4)

    with closing(TestClient(app)) as new_client:
        offer = new_client.get(open_path)
        assert offer.status_code == 200
        history = offer.json()
        restored = history["session"]
        assert restored["id"] == session["id"]
        assert restored["document_id"] == session["document_id"]
        assert restored["status"] == "ACTIVE"
        assert restored["ended_at"] is None
        assert datetime.fromisoformat(restored["started_at"]) == datetime.fromisoformat(session["started_at"])
        assert history["total"] == 4
        assert len(history["skips"]) == 1
        restored_skip = history["skips"][0]
        assert restored_skip["time_spent_ms"] == 1730
        assert datetime.fromisoformat(restored_skip["skipped_at"]) == datetime.fromisoformat(saved.json()["skipped_at"])
        saved_reviews = history["reviews"]
        assert len(saved_reviews) == 1
        reviewed_at = datetime.fromisoformat(saved_reviews[0].pop("reviewed_at"))
        assert reviewed_at >= datetime.fromisoformat(session["started_at"])
        assert saved_reviews == [{"rating": "HARD", "response_latency_ms": 3250, "time_spent_ms": 4100}]
        assert new_client.get(f"{path}/next-card").json() == before


def test_open_quiz_with_a_review_from_before_timing_was_saved(client, connection, data):
    session = start_quiz(client, data.lesson.id)
    with db_session(connection) as db, db.begin():
        db.add(ReviewLog(
            session_id=UUID(session["id"]), flashcard_id=data.draft.id,
            rating=RecallRating.GOOD, response_latency_ms=1375,
        ))
    history = client.get(f"/quiz/documents/{data.lesson.id}/open-session").json()
    assert history["reviews"][0]["time_spent_ms"] is None
    next_card = client.get(f"/quiz/sessions/{session['id']}/next-card").json()
    assert next_card["thinking_time_ms"] == 1375
    assert next_card["time_spent_ms"] == 0


def test_review_times_that_change_before_grading_require_accepting_the_new_interval(client, connection, data, monkeypatch):
    last_review = datetime(2026, 12, 2, tzinfo=UTC)
    due = last_review + timedelta(days=8)
    current_time = due - timedelta(seconds=1)

    class QuizClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return current_time.astimezone(tz)

    monkeypatch.setattr(quiz_service, "datetime", QuizClock)
    with db_session(connection) as db, db.begin():
        db.add(scheduled_state(data.student_id, data.approved.id, last_review))

    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    assert skip(client, path, data.draft.id).status_code == 201
    card = client.get(f"{path}/next-card").json()["card"]
    assert card["flashcard_id"] == str(data.approved.id)
    preview = card["review_in_seconds"]["GOOD"]

    current_time = due + timedelta(seconds=1)
    stale = review(client, path, data.approved.id, interval=preview)
    assert stale.status_code == 409
    refreshed = stale.json()["detail"]["review_in_seconds"]["GOOD"]
    assert refreshed != preview
    with db_session(connection) as db:
        state = db.scalars(select(FsrsState).where(FsrsState.flashcard_id == data.approved.id)).one()
        assert state.last_review == last_review
        assert state.due_at == due
        assert db.scalars(select(ReviewLog).where(ReviewLog.session_id == UUID(session["id"]))).all() == []

    saved = review(client, path, data.approved.id, interval=refreshed)
    assert saved.status_code == 201
    assert datetime.fromisoformat(saved.json()["due_at"]) == current_time + timedelta(seconds=refreshed)


def test_a_new_quiz_interrupts_only_the_previous_quiz_for_that_lesson(client, connection, data):
    with db_session(connection) as db, db.begin():
        second_lesson = Document(student_id=data.student_id, filename="Second lesson.pdf")
        db.add(second_lesson)
        db.flush()
        second_lesson_card = Flashcard(document_id=second_lesson.id, question="Question?", answer="Answer.")
        db.add_all([second_lesson_card, Flashcard(document_id=second_lesson.id, question="Q?", answer="A.")])

    first = start_quiz(client, data.lesson.id)
    first_path = f"/quiz/sessions/{first['id']}"
    assert skip(client, first_path, data.draft.id).status_code == 201
    second_lesson_session = start_quiz(client, second_lesson.id)
    second_lesson_path = f"/quiz/sessions/{second_lesson_session['id']}"
    assert skip(client, second_lesson_path, second_lesson_card.id).status_code == 201
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").json()["session"]["id"] == first["id"]

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(data.other_student_id, "student")
    other = start_quiz(client, data.other_lesson.id)
    assert client.get(f"{first_path}/next-card").status_code == 404
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").status_code == 404
    assert skip(client, first_path, data.approved.id).status_code == 404
    assert client.post("/quiz/sessions", json={"document_id": str(data.lesson.id)}).status_code == 404

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(data.student_id, "student")
    second = start_quiz(client, data.lesson.id)
    assert second["id"] != first["id"]
    assert client.get(f"{first_path}/next-card").status_code == 409
    assert review(client, first_path, data.approved.id).status_code == 409
    assert skip(client, first_path, data.approved.id).status_code == 409
    assert client.get(f"/quiz/documents/{data.lesson.id}/open-session").json() is None
    still_open = client.get(f"/quiz/documents/{second_lesson.id}/open-session").json()
    assert still_open["session"]["id"] == second_lesson_session["id"]
    assert still_open["session"]["status"] == "ACTIVE"
    with db_session(connection) as db:
        stale = db.get(ReviewSession, UUID(first["id"]))
        assert stale.status == SessionStatus.INTERRUPTED
        assert stale.ended_at is not None
        assert db.scalars(select(ReviewSkip.flashcard_id).where(ReviewSkip.session_id == stale.id)).one() == data.draft.id
        assert db.get(ReviewSession, UUID(other["id"])).status == SessionStatus.ACTIVE


def test_quiz_feed_uses_only_the_current_students_fsrs_state(client, connection, data):
    last_review = datetime.now(UTC) - timedelta(days=9)
    with db_session(connection) as db, db.begin():
        db.add(scheduled_state(data.other_student_id, data.draft.id, last_review))
        db.add(scheduled_state(data.student_id, data.approved.id, last_review))

    progress_path = f"/quiz/documents/{data.lesson.id}/progress"
    before = client.get(progress_path)
    assert before.status_code == 200
    before_counts = before.json()
    assert datetime.fromisoformat(before_counts.pop("next_due_at")) == last_review + timedelta(days=8)
    assert before_counts == {
        "total_cards": 2, "new_cards": 1, "learning_cards": 0, "learned_cards": 1, "due_cards": 1,
        "approved_cards": 1, "page_count": 2,
        "warning": "This document has 1 validated flashcards; 4 are recommended for 2 pages.",
        "warning_audience": "student",
        "uses_unvalidated_flashcards": True,
    }
    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    first = client.get(f"{path}/next-card").json()["card"]
    assert first["flashcard_id"] == str(data.approved.id)
    assert review(client, path, data.approved.id, "EASY", interval=first["review_in_seconds"]["EASY"]).status_code == 201
    assert client.get(f"{path}/next-card").json()["card"]["state"] == "NEW"
    assert review(client, path, data.draft.id, "AGAIN").status_code == 201
    with db_session(connection) as db:
        states = {
            state.user_id: state
            for state in db.scalars(select(FsrsState).where(FsrsState.flashcard_id == data.draft.id))
        }
        assert states[data.student_id].state == FsrsCardState.LEARNING
        assert states[data.student_id].repetitions == 1
        assert states[data.other_student_id].state == FsrsCardState.REVIEW
        assert states[data.other_student_id].due_at == last_review + timedelta(days=8)
        after_counts = client.get(progress_path).json()
        assert datetime.fromisoformat(after_counts.pop("next_due_at")) == states[data.student_id].due_at
        assert after_counts == {
            "total_cards": 2, "new_cards": 0, "learning_cards": 1, "learned_cards": 1, "due_cards": 0,
            "approved_cards": 1, "page_count": 2,
            "warning": "This document has 1 validated flashcards; 4 are recommended for 2 pages.",
            "warning_audience": "student",
            "uses_unvalidated_flashcards": True,
        }


def test_invalid_requests_leave_the_session_and_reviews_unchanged(client, connection, data):
    session = start_quiz(client, data.lesson.id)
    path = f"/quiz/sessions/{session['id']}"
    assert client.post("/quiz/sessions", json={"document_id": str(uuid4())}).status_code == 404
    assert client.post("/quiz/sessions", json={"document_id": str(data.rejected_lesson.id)}).status_code == 409
    assert client.get(f"/quiz/documents/{data.other_lesson.id}/progress").status_code == 404
    assert client.get(f"/quiz/documents/{uuid4()}/progress").status_code == 404
    assert client.get(f"/quiz/documents/{uuid4()}/open-session").status_code == 404
    assert client.get(f"/quiz/documents/{data.rejected_lesson.id}/progress").json() == {
        "total_cards": 0, "new_cards": 0, "learning_cards": 0, "learned_cards": 0, "due_cards": 0, "next_due_at": None,
        "approved_cards": 0, "page_count": None,
        "warning": None, "warning_audience": None, "uses_unvalidated_flashcards": False,
    }
    assert client.get(f"/quiz/sessions/{uuid4()}/next-card").status_code == 404
    assert skip(client, path, data.rejected.id).status_code == 404
    assert skip(client, path, data.other_card.id).status_code == 404
    assert skip(client, f"/quiz/sessions/{uuid4()}", data.draft.id).status_code == 404
    assert skip(client, path, "not-a-uuid").status_code == 422
    assert client.post(f"{path}/skips", json={"flashcard_id": str(data.draft.id)}).status_code == 422
    assert client.post(f"{path}/reviews", json={
        "flashcard_id": str(data.draft.id), "rating": "GOOD", "response_latency_ms": 1375,
    }).status_code == 422
    for invalid in (-1, 2**31, True, "1000", 1.5):
        assert skip(client, path, data.draft.id, invalid).status_code == 422
        assert review(client, path, data.draft.id, time_spent=invalid).status_code == 422
    assert review(client, path, data.rejected.id).status_code == 404
    assert review(client, path, data.other_card.id).status_code == 404
    assert review(client, path, data.draft.id, "INVALID").status_code == 422
    assert review(client, path, data.draft.id, latency=-1).status_code == 422
    assert review(client, path, data.draft.id, latency=2**31).status_code == 422
    assert review(client, path, data.draft.id, latency=True).status_code == 422

    with db_session(connection) as db:
        assert db.get(ReviewSession, UUID(session["id"])).status == SessionStatus.ACTIVE
        assert db.scalars(select(ReviewLog).where(ReviewLog.session_id == UUID(session["id"]))).all() == []
        assert db.scalars(select(ReviewSkip).where(ReviewSkip.session_id == UUID(session["id"]))).all() == []
        assert db.scalars(select(FsrsState).where(FsrsState.user_id == data.student_id)).all() == []
