from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.models.enums import ApprovalStatus, UserRole
from app.modules.fsrs.quiz_service import study_set_policy
from app.modules.materials.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_service import (
    FlashcardValidationForbiddenError,
    FlashcardValidationStatusError,
    MaterialsService,
)
from app.modules.validator.service import compute_validation_state


def _run_sync(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Expected coroutine to complete without suspending")


class FakeStudyMaterialRepository:
    def __init__(self):
        self.flashcard = None
        self.saved_status = None
        self.saved_validator_id = None
        self.saved_validated_at = None

    def update_flashcard_validation(self, document_id, flashcard_id, status, validator_id):
        if self.flashcard is None or self.flashcard.id != flashcard_id:
            return None
        if self.flashcard.document_id != document_id:
            return None
        self.saved_status = status
        self.saved_validator_id = validator_id
        self.saved_validated_at = datetime.now(UTC)
        self.flashcard.status = status
        self.flashcard.validated_by = validator_id
        self.flashcard.validated_at = self.saved_validated_at
        return self.flashcard


def test_validator_can_approve_or_reject_flashcard_and_is_recorded():
    repository = FakeStudyMaterialRepository()
    document_id, flashcard_id, validator_id = uuid4(), uuid4(), uuid4()
    repository.flashcard = SimpleNamespace(
        id=flashcard_id,
        document_id=document_id,
        status=ApprovalStatus.DRAFT,
        validated_by=None,
        validated_at=None,
    )
    service = MaterialsService(repository)

    approved = _run_sync(service.validate_flashcard(
        document_id=document_id,
        flashcard_id=flashcard_id,
        status=ApprovalStatus.APPROVED,
        validator_id=validator_id,
        validator_role=UserRole.VALIDATOR,
    ))

    assert approved.status == ApprovalStatus.APPROVED
    assert repository.saved_validator_id == validator_id
    assert repository.saved_validated_at is not None

    rejected = _run_sync(service.validate_flashcard(
        document_id=document_id,
        flashcard_id=flashcard_id,
        status=ApprovalStatus.REJECTED,
        validator_id=validator_id,
        validator_role=UserRole.VALIDATOR,
    ))
    assert rejected.status == ApprovalStatus.REJECTED


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.ADMIN])
def test_non_validator_cannot_validate_flashcard(role):
    service = MaterialsService(FakeStudyMaterialRepository())

    with pytest.raises(FlashcardValidationForbiddenError):
        _run_sync(service.validate_flashcard(
            document_id=uuid4(),
            flashcard_id=uuid4(),
            status=ApprovalStatus.APPROVED,
            validator_id=uuid4(),
            validator_role=role,
        ))


def test_validation_action_cannot_set_flashcard_back_to_draft():
    service = MaterialsService(FakeStudyMaterialRepository())

    with pytest.raises(FlashcardValidationStatusError):
        _run_sync(service.validate_flashcard(
            document_id=uuid4(),
            flashcard_id=uuid4(),
            status=ApprovalStatus.DRAFT,
            validator_id=uuid4(),
            validator_role=UserRole.VALIDATOR,
        ))


def test_validation_of_unknown_flashcard_returns_not_found():
    service = MaterialsService(FakeStudyMaterialRepository())

    with pytest.raises(FlashcardNotFoundError):
        _run_sync(service.validate_flashcard(
            document_id=uuid4(),
            flashcard_id=uuid4(),
            status=ApprovalStatus.APPROVED,
            validator_id=uuid4(),
            validator_role=UserRole.VALIDATOR,
        ))


def test_zero_approved_cards_uses_only_drafts_and_returns_fallback_warning():
    policy = study_set_policy(approved_count=0, page_count=4)

    assert policy.statuses == (ApprovalStatus.DRAFT,)
    assert policy.uses_unvalidated_flashcards is True
    assert policy.warning is not None
    assert "unvalidated" in policy.warning.lower()
    assert policy.warning_audience == "user"


def test_some_approved_cards_under_threshold_uses_approved_and_warns_student():
    policy = study_set_policy(approved_count=7, page_count=4)

    assert policy.statuses == (ApprovalStatus.APPROVED, ApprovalStatus.DRAFT)
    assert policy.uses_unvalidated_flashcards is True
    assert policy.warning is not None
    assert "7" in policy.warning
    assert "8" in policy.warning
    assert policy.warning_audience == "student"


def test_threshold_met_has_no_warning():
    policy = study_set_policy(approved_count=8, page_count=4)

    assert policy.statuses == (ApprovalStatus.APPROVED,)
    assert policy.uses_unvalidated_flashcards is False
    assert policy.warning is None
    assert policy.warning_audience is None


def test_compute_validation_state_reflects_all_four_states():
    assert compute_validation_state(0, 0, 3) == ("NO_FLASHCARDS", None)

    unvalidated_state, unvalidated_warning = compute_validation_state(5, 0, 3)
    assert unvalidated_state == "UNVALIDATED"
    assert unvalidated_warning is not None

    insufficient_state, insufficient_warning = compute_validation_state(6, 4, 3)
    assert insufficient_state == "INSUFFICIENT"
    assert insufficient_warning is not None

    validated_state, validated_warning = compute_validation_state(6, 6, 3)
    assert validated_state == "VALIDATED"
    assert validated_warning is None
