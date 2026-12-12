from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
import pytest

from app.models.enums import ApprovalStatus, ProcessingStatus
from app.modules.admin.auth import CurrentUser
from app.modules.generation.schemas import FlashcardValidationRequest
from app.modules.validator.routes import (
    get_document_detail,
    get_overview,
    list_documents,
    regenerate_document_flashcards,
    require_validator,
    validate_document_flashcard,
)
from app.modules.validator.schemas import (
    ValidatorDashboardOverview,
    ValidatorDocumentDetail,
    ValidatorDocumentSummary,
    ValidatorFlashcardItem,
)


def _run_sync(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Expected coroutine to complete without suspending")


class FakeValidatorService:
    def __init__(self, doc_id, student_id, card_id):
        self.doc_id = doc_id
        self.student_id = student_id
        self.card_id = card_id

    def get_overview(self, validator_id):
        return ValidatorDashboardOverview(
            total_documents=1,
            unvalidated_documents=1,
            insufficient_documents=0,
            validated_documents=0,
            pending_flashcards=2,
            approved_flashcards=0,
            rejected_flashcards=0,
            assigned_students=0,
        )

    def list_documents(self, validator_id, *, assigned_only=False):
        return [
            ValidatorDocumentSummary(
                id=self.doc_id,
                title="Sample",
                filename="sample.pdf",
                status=ProcessingStatus.COMPLETED,
                page_count=2,
                uploaded_at=datetime.now(UTC),
                student_id=self.student_id,
                student_name="Student",
                student_email="student@example.com",
                total_flashcards=2,
                approved_count=0,
                rejected_count=0,
                draft_count=2,
                recommended_approved_count=4,
                validation_state="UNVALIDATED",
                policy_warning="This document has no validated flashcards. You will be tested with a set of unvalidated flashcards.",
            )
        ]

    def get_document_detail(self, validator_id, document_id):
        return ValidatorDocumentDetail(
            id=self.doc_id,
            title="Sample",
            filename="sample.pdf",
            status=ProcessingStatus.COMPLETED,
            page_count=2,
            uploaded_at=datetime.now(UTC),
            student_id=self.student_id,
            student_name="Student",
            student_email="student@example.com",
            total_flashcards=2,
            approved_count=0,
            rejected_count=0,
            draft_count=2,
            recommended_approved_count=4,
            validation_state="UNVALIDATED",
            policy_warning="This document has no validated flashcards.",
            summary="Summary text",
            flashcards=[
                ValidatorFlashcardItem(
                    id=self.card_id,
                    document_id=self.doc_id,
                    question="Q?",
                    answer="A.",
                    status=ApprovalStatus.DRAFT,
                )
            ],
        )


class FakeMaterialsService:
    async def validate_flashcard(self, document_id, flashcard_id, status, validator_id, validator_role):
        return SimpleNamespace(
            id=flashcard_id,
            document_id=document_id,
            question="Q?",
            answer="A.",
            status=status,
            validated_by=validator_id,
            validated_at=datetime.now(UTC),
            citations=[],
        )

    async def request_regeneration(self, document_id, triggered_by_user_id, job_queue):
        return f"regen:{document_id}:deadbeef"


@pytest.mark.parametrize("role", ["student", "admin"])
def test_require_validator_rejects_non_validators(role):
    with pytest.raises(HTTPException) as exc:
        require_validator(CurrentUser(uuid4(), role))
    assert exc.value.status_code == 403


def test_validator_routes_return_expected_payloads():
    doc_id, student_id, validator_id, card_id = uuid4(), uuid4(), uuid4(), uuid4()
    validator = require_validator(CurrentUser(validator_id, "validator"))
    validator_service = FakeValidatorService(doc_id, student_id, card_id)
    materials_service = FakeMaterialsService()

    ov = get_overview(validator=validator, service=validator_service)
    assert ov.unvalidated_documents == 1

    docs = list_documents(assigned_only=False, validator=validator, service=validator_service)
    assert docs[0].validation_state == "UNVALIDATED"

    detail = get_document_detail(document_id=doc_id, validator=validator, service=validator_service)
    assert detail.flashcards[0].status == ApprovalStatus.DRAFT

    patched = _run_sync(
        validate_document_flashcard(
            document_id=doc_id,
            flashcard_id=card_id,
            body=FlashcardValidationRequest(status="APPROVED"),
            validator=validator,
            materials_service=materials_service,
        )
    )
    assert patched.status == "APPROVED"

    fake_request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(job_queue=None)))
    regen_res = _run_sync(
        regenerate_document_flashcards(
            document_id=doc_id,
            request=fake_request,
            validator=validator,
            materials_service=materials_service,
        )
    )
    assert regen_res.document_id == doc_id
    assert regen_res.job_id == f"regen:{doc_id}:deadbeef"
    assert regen_res.status == ProcessingStatus.QUEUED
