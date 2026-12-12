from dataclasses import dataclass
from uuid import UUID

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.app import app
from app.database.connection import engine
from app.database.session import get_db
from app.models import Citation, Document, Flashcard
from app.models.enums import ApprovalStatus, MentorshipStatus, ProcessingStatus
from app.models.users import StudentValidator
from app.modules.admin.auth import CurrentUser, get_current_user
from app.modules.materials.materials_repository import StudyMaterialRepository


@dataclass
class ValidatorTestData:
    student_id: UUID
    validator_id: UUID
    admin_id: UUID
    document: Document
    draft_card: Flashcard
    second_draft_card: Flashcard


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
        student_id = db.execute(
            text("INSERT INTO users (email, full_name, role, status) VALUES ('student_v@example.com', 'Student One', 'student', 'ACTIVE') RETURNING id")
        ).scalar_one()
        validator_id = db.execute(
            text("INSERT INTO users (email, full_name, role, status) VALUES ('validator_v@example.com', 'Validator One', 'validator', 'ACTIVE') RETURNING id")
        ).scalar_one()
        admin_id = db.execute(
            text("SELECT id FROM users WHERE role = 'admin' LIMIT 1")
        ).scalar_one()

        doc = Document(
            student_id=student_id,
            title="Accessible Biology",
            filename="biology.pdf",
            page_count=1,
            text="--- Page 1 ---\nCells are the basic structural and functional units of life.",
            status=ProcessingStatus.COMPLETED,
        )
        db.add(doc)
        db.flush()

        c1 = Flashcard(document_id=doc.id, question="Q1?", answer="A1.", status=ApprovalStatus.DRAFT)
        c2 = Flashcard(document_id=doc.id, question="Q2?", answer="A2.", status=ApprovalStatus.DRAFT)
        db.add_all([c1, c2])

    return ValidatorTestData(student_id, validator_id, admin_id, doc, c1, c2)


@pytest.fixture
def client(connection, data):
    def override_db():
        with db_session(connection) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(data.validator_id, "validator")
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        app.dependency_overrides.pop(get_db)
        app.dependency_overrides.pop(get_current_user)


def test_only_validator_role_can_access_validator_endpoints(client, data):
    for role, uid in [("student", data.student_id), ("admin", data.admin_id)]:
        app.dependency_overrides[get_current_user] = lambda r=role, u=uid: CurrentUser(u, r)
        assert client.get("/validator/overview").status_code == 403
        assert client.get("/validator/documents").status_code == 403
        assert client.get(f"/validator/documents/{data.document.id}").status_code == 403
        assert client.patch(
            f"/validator/documents/{data.document.id}/flashcards/{data.draft_card.id}",
            json={"status": "APPROVED"},
        ).status_code == 403
        assert client.patch(
            f"/materials/validation/documents/{data.document.id}/flashcards/{data.draft_card.id}",
            json={"status": "APPROVED"},
        ).status_code == 403


def test_validator_can_review_document_and_validate_flashcards(client, connection, data):
    docs_res = client.get("/validator/documents")
    assert docs_res.status_code == 200
    doc_item = next(d for d in docs_res.json() if d["id"] == str(data.document.id))
    assert doc_item["validation_state"] == "UNVALIDATED"
    assert doc_item["approved_count"] == 0
    assert doc_item["draft_count"] == 2
    assert doc_item["recommended_approved_count"] == 2

    approve_res = client.patch(
        f"/validator/documents/{data.document.id}/flashcards/{data.draft_card.id}",
        json={"status": "APPROVED"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "APPROVED"

    detail_mid = client.get(f"/validator/documents/{data.document.id}").json()
    assert detail_mid["validation_state"] == "INSUFFICIENT"
    assert detail_mid["approved_count"] == 1

    reject_res = client.patch(
        f"/validator/documents/{data.document.id}/flashcards/{data.second_draft_card.id}",
        json={"status": "REJECTED"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "REJECTED"

    # Re-approve second card to meet 2 * 1 page threshold.
    assert client.patch(
        f"/validator/documents/{data.document.id}/flashcards/{data.second_draft_card.id}",
        json={"status": "APPROVED"},
    ).status_code == 200

    detail_final = client.get(f"/validator/documents/{data.document.id}").json()
    assert detail_final["validation_state"] == "VALIDATED"
    assert detail_final["policy_warning"] is None
    assert detail_final["approved_count"] == 2


def test_validator_can_assign_and_unassign_student_in_db(client, connection, data):
    assign_res = client.post(f"/validator/students/{data.student_id}/assign")
    assert assign_res.status_code == 200
    assert assign_res.json()["mentorship_status"] == "ACTIVE"

    with db_session(connection) as db:
        link = db.scalar(
            select(StudentValidator).where(
                StudentValidator.student_id == data.student_id,
                StudentValidator.validator_id == data.validator_id,
            )
        )
        assert link is not None
        assert link.status == MentorshipStatus.ACTIVE

    assigned_docs = client.get("/validator/documents", params={"assigned_only": True}).json()
    assert any(d["id"] == str(data.document.id) for d in assigned_docs)

    unassign_res = client.delete(f"/validator/students/{data.student_id}/assign")
    assert unassign_res.status_code == 204


def test_manual_regenerate_requires_over_50_percent_rejected_and_preserves_approved(
    client, connection, data
):
    class RecordingJobQueue:
        def __init__(self):
            self.calls = []

        async def enqueue(self, func_name, *args, job_id=None):
            self.calls.append((func_name, args, job_id))
            return job_id

    queue = RecordingJobQueue()
    previous_queue = getattr(app.state, "job_queue", None)
    app.state.job_queue = queue
    try:
        # 1 of 2 rejected = 50% (NOT strictly > 50%) -> manual regenerate returns 409.
        assert client.patch(
            f"/validator/documents/{data.document.id}/flashcards/{data.draft_card.id}",
            json={"status": "REJECTED"},
        ).status_code == 200
        too_early = client.post(f"/validator/documents/{data.document.id}/regenerate")
        assert too_early.status_code == 409
        assert queue.calls == []

        # 2 of 2 rejected = 100% (> 50%) -> manual regenerate returns 202 and enqueues job.
        assert client.patch(
            f"/validator/documents/{data.document.id}/flashcards/{data.second_draft_card.id}",
            json={"status": "REJECTED"},
        ).status_code == 200
        regen = client.post(f"/validator/documents/{data.document.id}/regenerate")
        assert regen.status_code == 202
        payload = regen.json()
        assert payload["status"] == "QUEUED"
        assert payload["job_id"].startswith(f"regen:{data.document.id}:")
        assert len(queue.calls) == 1
        func_name, args, job_id = queue.calls[0]
        assert func_name == "generate_study_material_task"
        assert args == (str(data.document.id), str(data.validator_id), None, None, True, True)
        assert job_id == payload["job_id"]

        detail = client.get(f"/validator/documents/{data.document.id}").json()
        assert detail["status"] == "QUEUED"
    finally:
        app.state.job_queue = previous_queue


def test_save_study_material_preserve_approved_keeps_approved_and_resets_rejected(connection, data):
    with db_session(connection) as db:
        repo = StudyMaterialRepository(db)
        repo.update_flashcard_validation(
            data.document.id, data.draft_card.id, ApprovalStatus.APPROVED, data.validator_id
        )
        repo.update_flashcard_validation(
            data.document.id, data.second_draft_card.id, ApprovalStatus.REJECTED, data.validator_id
        )

        replacement_cards = [
            Flashcard(document_id=data.document.id, question="Q1?", answer="Dup of approved."),
            Flashcard(document_id=data.document.id, question="New Q3?", answer="New A3."),
            Flashcard(document_id=data.document.id, question="New Q4?", answer="New A4."),
        ]
        repo.save_study_material(
            data.document.id,
            "Updated summary",
            Citation(page_number=1, source_excerpt="Cells are basic units."),
            replacement_cards,
            preserve_approved=True,
        )

        saved = repo.find_flashcards(data.document.id)
        assert len(saved) == 2
        approved = [c for c in saved if c.status == ApprovalStatus.APPROVED]
        drafts = [c for c in saved if c.status == ApprovalStatus.DRAFT]
        assert len(approved) == 1
        assert approved[0].id == data.draft_card.id
        assert approved[0].validated_by == data.validator_id
        assert len(drafts) == 1
        assert drafts[0].question == "New Q3?"
        assert drafts[0].validated_by is None
        assert drafts[0].validated_at is None
