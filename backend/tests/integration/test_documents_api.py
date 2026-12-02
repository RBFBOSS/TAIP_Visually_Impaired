from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.app import app
from app.database.connection import engine
from app.database.session import get_db
from app.models import Document
from app.models.enums import ProcessingStatus
from app.modules.pdf_upload.dependencies import CurrentUser, get_current_user


@dataclass
class Documents:
    student_id: UUID
    other_student_id: UUID
    older: Document
    newer: Document
    failed: Document
    other_lesson: Document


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
        now = datetime.now(timezone.utc)
        older = Document(
            student_id=student_id, title="Older lesson", filename="older.pdf",
            status=ProcessingStatus.COMPLETED, page_count=3, uploaded_at=now - timedelta(days=2),
        )
        newer = Document(
            student_id=student_id, title="Newer lesson", filename="newer.pdf",
            status=ProcessingStatus.COMPLETED, page_count=5, uploaded_at=now - timedelta(days=1),
        )
        failed = Document(
            student_id=student_id, title="Failed lesson", filename="failed.pdf",
            status=ProcessingStatus.FAILED, uploaded_at=now,
        )
        other = Document(student_id=other_student_id, title="Other lesson", filename="other.pdf")
        db.add_all([older, newer, failed, other])
        db.flush()

    return Documents(student_id, other_student_id, older, newer, failed, other)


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


def test_list_documents_returns_only_current_students_lessons_newest_first(client, data):
    response = client.get("/documents")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["id"] for item in body] == [str(data.failed.id), str(data.newer.id), str(data.older.id)]
    item = body[1]
    assert item["title"] == "Newer lesson"
    assert item["filename"] == "newer.pdf"
    assert item["status"] == "COMPLETED"
    assert item["page_count"] == 5
    assert "uploaded_at" in item


def test_list_documents_filters_by_status(client, data):
    response = client.get("/documents", params={"status": "FAILED"})
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [str(data.failed.id)]


def test_list_documents_empty_for_student_without_lessons(client, data):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(uuid4(), "student")
    try:
        response = client.get("/documents")
        assert response.status_code == 200, response.text
        assert response.json() == []
    finally:
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(data.student_id, "student")


def test_get_document_returns_lesson_for_owner(client, data):
    response = client.get(f"/documents/{data.newer.id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "Newer lesson"
    assert body["filename"] == "newer.pdf"
    assert body["page_count"] == 5


def test_get_document_hides_other_students_lesson(client, data):
    response = client.get(f"/documents/{data.other_lesson.id}")
    assert response.status_code == 404, response.text


def test_get_document_missing(client):
    response = client.get(f"/documents/{uuid4()}")
    assert response.status_code == 404, response.text
