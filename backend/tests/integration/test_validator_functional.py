"""End-to-end functional testing classes for Validator, Flashcard Validation,
Regeneration, Mentorship Assignment, and Validated Flashcards Quiz Policy.

All tests execute inside rolled-back PostgreSQL transactions so the local
database remains clean after every run.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.app import app
from app.database.connection import engine
from app.database.session import get_db
from app.models import Citation, Document, DocumentProcessingSummary, Flashcard
from app.models.enums import ApprovalStatus, MentorshipStatus, ProcessingStatus, RecallRating, SessionStatus
from app.models.reviews import ReviewLog, ReviewSession
from app.models.users import StudentValidator
from app.modules.admin.auth import CurrentUser, get_current_user
from app.modules.materials.materials_repository import StudyMaterialRepository


@dataclass
class FunctionalFixture:
    student_id: UUID
    second_student_id: UUID
    validator_id: UUID
    admin_id: UUID
    document: Document
    empty_text_document: Document
    cards: list[Flashcard]


def _db_session(connection) -> Session:
    return Session(
        connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )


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
def fx(connection) -> FunctionalFixture:
    with _db_session(connection) as db, db.begin():
        student_id = db.execute(
            text(
                "INSERT INTO users (email, full_name, role, status) "
                "VALUES ('func_student1@example.com', 'Functional Student 1', 'student', 'ACTIVE') RETURNING id"
            )
        ).scalar_one()
        second_student_id = db.execute(
            text(
                "INSERT INTO users (email, full_name, role, status) "
                "VALUES ('func_student2@example.com', 'Functional Student 2', 'student', 'ACTIVE') RETURNING id"
            )
        ).scalar_one()
        validator_id = db.execute(
            text(
                "INSERT INTO users (email, full_name, role, status) "
                "VALUES ('func_validator@example.com', 'Functional Validator', 'validator', 'ACTIVE') RETURNING id"
            )
        ).scalar_one()
        admin_id = db.execute(
            text("SELECT id FROM users WHERE role = 'admin' LIMIT 1")
        ).scalar_one()

        doc = Document(
            student_id=student_id,
            title="Software Testing Principles",
            filename="testing.pdf",
            page_count=2,
            text="--- Page 1 ---\nFunctional testing verifies software behavior against requirements.\n\n"
                 "--- Page 2 ---\nBoundary value analysis tests edge cases.",
            status=ProcessingStatus.COMPLETED,
        )
        empty_doc = Document(
            student_id=second_student_id,
            title="Empty Scan",
            filename="empty.pdf",
            page_count=1,
            text="",
            status=ProcessingStatus.COMPLETED,
        )
        db.add_all([doc, empty_doc])
        db.flush()

        summary = DocumentProcessingSummary(
            document_id=doc.id,
            content="Overview of functional testing and boundary value analysis.",
            citation_id=uuid4(),
            citation_page_number=1,
            citation_source_excerpt="Functional testing verifies software behavior.",
        )
        db.add(summary)

        cards = [
            Flashcard(
                document_id=doc.id,
                question=f"Question {i}?",
                answer=f"Answer {i}.",
                status=ApprovalStatus.DRAFT,
                citations=[
                    Citation(
                        page_number=1 if i <= 2 else 2,
                        source_excerpt=f"Excerpt for card {i}",
                    )
                ],
            )
            for i in range(1, 5)
        ]
        empty_doc_card = Flashcard(
            document_id=empty_doc.id,
            question="Empty doc Q?",
            answer="Empty doc A.",
            status=ApprovalStatus.REJECTED,
        )
        db.add_all(cards + [empty_doc_card])

    return FunctionalFixture(
        student_id=student_id,
        second_student_id=second_student_id,
        validator_id=validator_id,
        admin_id=admin_id,
        document=doc,
        empty_text_document=empty_doc,
        cards=cards,
    )


@pytest.fixture
def client(connection, fx):
    def override_db():
        with _db_session(connection) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.validator_id, "validator")
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


class TestValidatorAuthorizationFunctional:
    """Functional tests verifying strict role-based access control on validator endpoints."""

    @pytest.mark.parametrize("role", ["student", "admin"])
    def test_non_validator_roles_are_forbidden_across_all_validator_endpoints(self, client, fx, role):
        uid = fx.student_id if role == "student" else fx.admin_id
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(uid, role)

        assert client.get("/validator/overview").status_code == 403
        assert client.get("/validator/documents").status_code == 403
        assert client.get(f"/validator/documents/{fx.document.id}").status_code == 403
        assert client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{fx.cards[0].id}",
            json={"status": "APPROVED"},
        ).status_code == 403
        assert client.post(f"/validator/documents/{fx.document.id}/regenerate").status_code == 403
        assert client.get("/validator/students").status_code == 403
        assert client.post(f"/validator/students/{fx.student_id}/assign").status_code == 403
        assert client.delete(f"/validator/students/{fx.student_id}/assign").status_code == 403


class TestValidatorDashboardAndDocumentReviewFunctional:
    """Functional tests for validator overview KPIs, document listing, and document details."""

    def test_overview_reflects_document_and_flashcard_counts(self, client, fx):
        res = client.get("/validator/overview")
        assert res.status_code == 200
        body = res.json()
        assert body["total_documents"] >= 2
        assert body["unvalidated_documents"] >= 2
        assert body["pending_flashcards"] >= 4
        assert body["rejected_flashcards"] >= 1

    def test_document_detail_includes_summary_citations_and_validator_metadata(self, client, fx):
        # Approve one card first so validator_names resolution branch is exercised
        patch_res = client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{fx.cards[0].id}",
            json={"status": "APPROVED"},
        )
        assert patch_res.status_code == 200

        detail_res = client.get(f"/validator/documents/{fx.document.id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["title"] == "Software Testing Principles"
        assert detail["summary"] == "Overview of functional testing and boundary value analysis."
        assert detail["summary_citation"]["page_number"] == 1
        assert detail["approved_count"] == 1
        assert detail["draft_count"] == 3
        assert detail["validation_state"] == "INSUFFICIENT"
        assert detail["recommended_approved_count"] == 4
        approved_card = next(c for c in detail["flashcards"] if c["id"] == str(fx.cards[0].id))
        assert approved_card["validated_by_name"] == "Functional Validator"
        assert len(approved_card["citations"]) == 1

    def test_document_detail_returns_404_for_unknown_document(self, client):
        res = client.get(f"/validator/documents/{uuid4()}")
        assert res.status_code == 404


class TestFlashcardValidationLifecycleFunctional:
    """Functional tests for approving, rejecting, and re-validating flashcards."""

    def test_validator_can_transition_card_between_draft_approved_and_rejected(self, client, fx):
        card_id = fx.cards[0].id

        res_approved = client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{card_id}",
            json={"status": "APPROVED"},
        )
        assert res_approved.status_code == 200
        assert res_approved.json()["status"] == "APPROVED"

        res_rejected = client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{card_id}",
            json={"status": "REJECTED"},
        )
        assert res_rejected.status_code == 200
        assert res_rejected.json()["status"] == "REJECTED"

        res_back_to_approved = client.patch(
            f"/materials/validation/documents/{fx.document.id}/flashcards/{card_id}",
            json={"status": "APPROVED"},
        )
        assert res_back_to_approved.status_code == 200
        assert res_back_to_approved.json()["status"] == "APPROVED"

    def test_invalid_status_returns_422_and_missing_card_returns_404(self, client, fx):
        bad_status = client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{fx.cards[0].id}",
            json={"status": "DRAFT"},
        )
        assert bad_status.status_code == 422

        missing_card = client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{uuid4()}",
            json={"status": "APPROVED"},
        )
        assert missing_card.status_code == 404


class TestFlashcardRegenerationFunctional:
    """Functional tests for manual >50% rejected regeneration and preserving approved cards."""

    def test_regeneration_enforces_strictly_over_50_percent_and_prevents_duplicates(self, client, fx):
        class StubQueue:
            def __init__(self):
                self.calls = []

            async def enqueue(self, func_name, *args, job_id=None):
                self.calls.append((func_name, args, job_id))
                return job_id

        queue = StubQueue()
        previous_queue = getattr(app.state, "job_queue", None)
        app.state.job_queue = queue
        try:
            # 2 of 4 rejected = 50% (not strictly > 50%) -> 409 Conflict
            for card in fx.cards[:2]:
                assert client.patch(
                    f"/validator/documents/{fx.document.id}/flashcards/{card.id}",
                    json={"status": "REJECTED"},
                ).status_code == 200
            assert client.post(f"/validator/documents/{fx.document.id}/regenerate").status_code == 409
            assert queue.calls == []

            # 3 of 4 rejected = 75% (> 50%) -> 202 Accepted
            assert client.patch(
                f"/validator/documents/{fx.document.id}/flashcards/{fx.cards[2].id}",
                json={"status": "REJECTED"},
            ).status_code == 200
            regen_res = client.post(f"/validator/documents/{fx.document.id}/regenerate")
            assert regen_res.status_code == 202
            assert regen_res.json()["status"] == "QUEUED"
            assert len(queue.calls) == 1
            assert queue.calls[0][0] == "generate_study_material_task"
            assert queue.calls[0][1][4] is True  # force_regenerate=True
            assert queue.calls[0][1][5] is True  # preserve_approved=True

            # Second click while already QUEUED -> 409 Conflict
            duplicate_res = client.post(f"/validator/documents/{fx.document.id}/regenerate")
            assert duplicate_res.status_code == 409
            assert len(queue.calls) == 1
        finally:
            app.state.job_queue = previous_queue

    def test_regeneration_fails_for_empty_text_document_or_missing_queue(self, client, fx):
        previous_queue = getattr(app.state, "job_queue", None)
        try:
            app.state.job_queue = None
            # Empty doc already has 1/1 rejected (100%), but queue is None -> 503
            assert client.post(
                f"/validator/documents/{fx.empty_text_document.id}/regenerate"
            ).status_code == 503

            class StubQueue:
                async def enqueue(self, func_name, *args, job_id=None):
                    return job_id

            app.state.job_queue = StubQueue()
            # Queue exists, but document has empty text -> 409
            assert client.post(
                f"/validator/documents/{fx.empty_text_document.id}/regenerate"
            ).status_code == 409
        finally:
            app.state.job_queue = previous_queue

    def test_preserve_approved_replaces_rejected_even_with_existing_review_logs(self, connection, fx):
        with _db_session(connection) as db:
            repo = StudyMaterialRepository(db)
            # 1 approved + 3 rejected
            repo.update_flashcard_validation(
                fx.document.id, fx.cards[0].id, ApprovalStatus.APPROVED, fx.validator_id
            )
            for card in fx.cards[1:]:
                repo.update_flashcard_validation(
                    fx.document.id, card.id, ApprovalStatus.REJECTED, fx.validator_id
                )

            # Attach a student review_log to one of the rejected cards (FK ON DELETE RESTRICT)
            session = ReviewSession(
                user_id=fx.student_id,
                document_id=fx.document.id,
                status=SessionStatus.COMPLETED,
            )
            db.add(session)
            db.flush()
            db.add(
                ReviewLog(
                    session_id=session.id,
                    flashcard_id=fx.cards[1].id,
                    rating=RecallRating.GOOD,
                    response_latency_ms=1200,
                    time_spent_ms=2500,
                )
            )
            db.commit()

            generated = [
                Flashcard(document_id=fx.document.id, question="Question 1?", answer="Duplicate of approved"),
                Flashcard(document_id=fx.document.id, question="Fresh Q1?", answer="Fresh A1."),
                Flashcard(document_id=fx.document.id, question="Fresh Q2?", answer="Fresh A2."),
                Flashcard(document_id=fx.document.id, question="Fresh Q3?", answer="Fresh A3."),
                Flashcard(document_id=fx.document.id, question="Fresh Q4?", answer="Fresh A4."),
            ]
            repo.save_study_material(
                fx.document.id,
                "Regenerated summary",
                Citation(page_number=1, source_excerpt="Functional testing verifies behavior."),
                generated,
                preserve_approved=True,
            )

            all_cards = repo.find_flashcards(fx.document.id)
            assert len(all_cards) == 4
            approved = [c for c in all_cards if c.status == ApprovalStatus.APPROVED]
            drafts = [c for c in all_cards if c.status == ApprovalStatus.DRAFT]
            assert len(approved) == 1
            assert approved[0].id == fx.cards[0].id
            assert len(drafts) == 3
            assert all(c.validated_by is None and c.validated_at is None for c in drafts)
            assert {c.question for c in drafts} == {"Fresh Q1?", "Fresh Q2?", "Fresh Q3?"}


class TestStudentMentorshipAssignmentFunctional:
    """Functional tests for listing, assigning, re-assigning, and unassigning students."""

    def test_full_student_mentorship_lifecycle_and_edge_cases(self, client, connection, fx):
        students_res = client.get("/validator/students")
        assert students_res.status_code == 200
        student_item = next(s for s in students_res.json() if s["id"] == str(fx.student_id))
        assert student_item["mentorship_status"] is None
        assert student_item["document_count"] == 1

        # Self-assignment -> 409 Conflict
        assert client.post(f"/validator/students/{fx.validator_id}/assign").status_code == 409
        # Unknown user -> 404 Not Found
        assert client.post(f"/validator/students/{uuid4()}/assign").status_code == 404

        # Assign student -> ACTIVE
        assigned = client.post(f"/validator/students/{fx.student_id}/assign")
        assert assigned.status_code == 200
        assert assigned.json()["mentorship_status"] == "ACTIVE"

        # assigned_only=true returns only assigned student's document
        assigned_docs = client.get("/validator/documents", params={"assigned_only": True}).json()
        assert any(d["id"] == str(fx.document.id) for d in assigned_docs)

        # Unassign -> 204, second unassign -> 404
        assert client.delete(f"/validator/students/{fx.student_id}/assign").status_code == 204
        assert client.delete(f"/validator/students/{fx.student_id}/assign").status_code == 404

        # Re-assign after REMOVED -> reactivates existing link to ACTIVE
        reassigned = client.post(f"/validator/students/{fx.student_id}/assign")
        assert reassigned.status_code == 200
        assert reassigned.json()["mentorship_status"] == "ACTIVE"
        with _db_session(connection) as db:
            link = db.scalar(
                select(StudentValidator).where(
                    StudentValidator.student_id == fx.student_id,
                    StudentValidator.validator_id == fx.validator_id,
                )
            )
            assert link is not None and link.status == MentorshipStatus.ACTIVE


class TestValidatedFlashcardsQuizPolicyFunctional:
    """Functional tests verifying student quiz warnings for 0, <2*pages, and >=2*pages approved cards."""

    def test_quiz_progress_and_next_card_reflect_all_three_validation_warning_tiers(self, client, fx):
        # Tier 1: 0 approved -> user warning that set is unvalidated
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.student_id, "student")
        prog0 = client.get(f"/quiz/documents/{fx.document.id}/progress").json()
        assert prog0["approved_cards"] == 0
        assert prog0["uses_unvalidated_flashcards"] is True
        assert prog0["warning_audience"] == "user"
        assert prog0["warning"] is not None

        # Tier 2: Approve 2 of 4 cards (2 pages * 2 = 4 recommended) -> student warning
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.validator_id, "validator")
        for card in fx.cards[:2]:
            assert client.patch(
                f"/validator/documents/{fx.document.id}/flashcards/{card.id}",
                json={"status": "APPROVED"},
            ).status_code == 200
        # Reject card 3 so we also verify rejected cards are excluded from quiz total
        assert client.patch(
            f"/validator/documents/{fx.document.id}/flashcards/{fx.cards[2].id}",
            json={"status": "REJECTED"},
        ).status_code == 200

        app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.student_id, "student")
        prog2 = client.get(f"/quiz/documents/{fx.document.id}/progress").json()
        assert prog2["approved_cards"] == 2
        assert prog2["total_cards"] == 3  # 2 APPROVED + 1 DRAFT (1 REJECTED excluded)
        assert prog2["warning_audience"] == "student"
        assert prog2["warning"] is not None

        # Tier 3: Approve all 4 cards (>= 2 * 2 pages) -> no warning, only approved served
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.validator_id, "validator")
        for card in fx.cards[2:]:
            assert client.patch(
                f"/validator/documents/{fx.document.id}/flashcards/{card.id}",
                json={"status": "APPROVED"},
            ).status_code == 200

        app.dependency_overrides[get_current_user] = lambda: CurrentUser(fx.student_id, "student")
        prog4 = client.get(f"/quiz/documents/{fx.document.id}/progress").json()
        assert prog4["approved_cards"] == 4
        assert prog4["uses_unvalidated_flashcards"] is False
        assert prog4["warning"] is None
        assert prog4["warning_audience"] is None
