"""Unit and functional testing classes for the Validator and Study Materials components.

Covers:
- Validation state computation and student quiz warning policy
- ValidatorService (overview, document listing, document detail, mentorship links)
- Validator FastAPI routes and authorization/error handling
- MaterialsService (CRUD, flashcard validation, >50% regeneration threshold & enqueueing)
- Materials FastAPI routes and document access control
"""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import HTTPException
import pytest

from app.models.enums import AccountStatus, ApprovalStatus, MentorshipStatus, ProcessingStatus, UserRole
from app.modules.admin.auth import CurrentUser
from app.modules.fsrs.quiz_service import study_set_policy
from app.modules.generation.schemas import FlashcardValidationRequest
from app.modules.materials.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_service import (
    FlashcardValidationForbiddenError,
    FlashcardValidationStatusError,
    MaterialsService,
    RegenerationNotEligibleError,
    RegenerationUnavailableError,
    should_regenerate_flashcards,
)
from app.modules.materials.routes import (
    check_document_access,
    get_flashcard,
    get_flashcards,
    get_summary,
    validate_flashcard,
)
from app.modules.validator.routes import (
    assign_student,
    get_document_detail,
    get_overview,
    list_documents,
    list_students,
    regenerate_document_flashcards,
    require_validator,
    unassign_student,
    validate_document_flashcard,
)
from app.modules.validator.schemas import (
    ValidatorDashboardOverview,
    ValidatorDocumentDetail,
    ValidatorDocumentSummary,
    ValidatorFlashcardItem,
    ValidatorStudentItem,
)
from app.modules.validator.service import (
    ValidatorConflictError,
    ValidatorNotFoundError,
    compute_validation_state,
)


def _run_sync(coro):
    """Drive non-suspending coroutines synchronously without an event loop."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Expected coroutine to complete without suspending")


class InMemoryStudyMaterialRepository:
    """In-memory repository double for deterministic MaterialsService testing."""

    def __init__(self, *, total_cards: int = 0, rejected_count: int = 0, can_queue: bool = True):
        self.summary_by_doc: dict[UUID, tuple[str, object]] = {}
        self.flashcards_by_doc: dict[UUID, list] = {}
        self.flashcards_by_id: dict[UUID, object] = {}
        self.total_cards = total_cards
        self.rejected_count = rejected_count
        self.can_queue = can_queue
        self.queued_docs: list[UUID] = []
        self.reset_calls: list[tuple[UUID, ProcessingStatus]] = []
        self.deleted_docs: list[UUID] = []

    def save_study_material(self, document_id, summary, summary_citation, flashcards):
        self.summary_by_doc[document_id] = (summary, summary_citation)
        self.flashcards_by_doc[document_id] = list(flashcards)
        for fc in flashcards:
            self.flashcards_by_id[fc.id] = fc

    def delete_for_document(self, document_id):
        self.deleted_docs.append(document_id)
        self.summary_by_doc.pop(document_id, None)
        for fc in self.flashcards_by_doc.pop(document_id, []):
            self.flashcards_by_id.pop(fc.id, None)

    def find_summary(self, document_id):
        return self.summary_by_doc.get(document_id)

    def find_flashcards(self, document_id):
        return list(self.flashcards_by_doc.get(document_id, []))

    def find_flashcard_by_id(self, flashcard_id):
        return self.flashcards_by_id.get(flashcard_id)

    def update_flashcard_validation(self, document_id, flashcard_id, status, validator_id):
        card = self.flashcards_by_id.get(flashcard_id)
        if card is None or card.document_id != document_id:
            return None
        card.status = status
        card.validated_by = validator_id
        card.validated_at = datetime.now(UTC)
        return card

    def count_flashcard_statuses(self, document_id):
        if document_id in self.flashcards_by_doc:
            cards = self.flashcards_by_doc[document_id]
            return len(cards), sum(1 for c in cards if c.status == ApprovalStatus.REJECTED)
        return self.total_cards, self.rejected_count

    def mark_document_queued_for_regeneration(self, document_id):
        if not self.can_queue:
            return False
        self.queued_docs.append(document_id)
        return True

    def reset_document_status(self, document_id, status):
        self.reset_calls.append((document_id, status))


class RecordingJobQueue:
    """In-memory ARQ job queue double."""

    def __init__(self, *, should_fail: bool = False):
        self.should_fail = should_fail
        self.calls: list[tuple[str, tuple, str | None]] = []

    async def enqueue(self, func_name, *args, job_id=None):
        if self.should_fail:
            raise RuntimeError("Redis broker unavailable")
        self.calls.append((func_name, args, job_id))
        return job_id


class StubValidatorService:
    """Configurable ValidatorService double for route-level testing."""

    def __init__(self, *, raise_not_found: bool = False, raise_conflict: bool = False):
        self.raise_not_found = raise_not_found
        self.raise_conflict = raise_conflict
        self.unassigned_pairs: list[tuple[UUID, UUID]] = []

    def get_overview(self, validator_id: UUID) -> ValidatorDashboardOverview:
        return ValidatorDashboardOverview(
            total_documents=3,
            unvalidated_documents=1,
            insufficient_documents=1,
            validated_documents=1,
            pending_flashcards=5,
            approved_flashcards=8,
            rejected_flashcards=2,
            assigned_students=1,
        )

    def list_documents(self, validator_id: UUID, *, assigned_only: bool = False):
        return [
            ValidatorDocumentSummary(
                id=uuid4(),
                title="Linear Algebra",
                filename="linalg.pdf",
                status=ProcessingStatus.COMPLETED,
                page_count=3,
                uploaded_at=datetime.now(UTC),
                student_id=uuid4(),
                student_name="Alice",
                student_email="alice@example.com",
                is_assigned_student=assigned_only,
                total_flashcards=6,
                approved_count=2,
                rejected_count=1,
                draft_count=3,
                recommended_approved_count=6,
                validation_state="INSUFFICIENT",
                policy_warning="Only 2 of 6 recommended flashcards are validated.",
            )
        ]

    def get_document_detail(self, validator_id: UUID, document_id: UUID):
        if self.raise_not_found:
            raise ValidatorNotFoundError(f"Document {document_id} not found.")
        return ValidatorDocumentDetail(
            id=document_id,
            title="Linear Algebra",
            filename="linalg.pdf",
            status=ProcessingStatus.COMPLETED,
            page_count=2,
            uploaded_at=datetime.now(UTC),
            student_id=uuid4(),
            student_name="Alice",
            student_email="alice@example.com",
            total_flashcards=1,
            approved_count=0,
            rejected_count=0,
            draft_count=1,
            recommended_approved_count=4,
            validation_state="UNVALIDATED",
            policy_warning="Unvalidated set.",
            summary="Vectors and matrices.",
            flashcards=[
                ValidatorFlashcardItem(
                    id=uuid4(),
                    document_id=document_id,
                    question="What is a vector?",
                    answer="An element of a vector space.",
                    status=ApprovalStatus.DRAFT,
                )
            ],
        )

    def list_students(self, validator_id: UUID):
        return [
            ValidatorStudentItem(
                id=uuid4(),
                full_name="Alice",
                email="alice@example.com",
                status=AccountStatus.ACTIVE,
                mentorship_status=MentorshipStatus.ACTIVE,
                document_count=2,
                unvalidated_documents_count=1,
            )
        ]

    def assign_student(self, validator_id: UUID, student_id: UUID):
        if self.raise_not_found:
            raise ValidatorNotFoundError("Student account not found.")
        if self.raise_conflict:
            raise ValidatorConflictError("Cannot assign yourself as a student.")
        return ValidatorStudentItem(
            id=student_id,
            full_name="Alice",
            email="alice@example.com",
            status=AccountStatus.ACTIVE,
            mentorship_status=MentorshipStatus.ACTIVE,
            document_count=1,
            unvalidated_documents_count=1,
        )

    def unassign_student(self, validator_id: UUID, student_id: UUID):
        if self.raise_not_found:
            raise ValidatorNotFoundError("Student assignment not found.")
        self.unassigned_pairs.append((validator_id, student_id))


class StubMaterialsService:
    """Configurable MaterialsService double for route error/success testing."""

    def __init__(self, *, error: Exception | None = None, summary=None, flashcards=None, card=None):
        self.error = error
        self.summary = summary
        self.flashcards = flashcards or []
        self.card = card

    async def load_summary(self, document_id: UUID):
        return self.summary

    async def load_flashcards(self, document_id: UUID):
        return self.flashcards

    async def load_flashcard(self, flashcard_id: UUID):
        if self.error:
            raise self.error
        return self.card

    async def validate_flashcard(self, document_id, flashcard_id, status, validator_id, validator_role):
        if self.error:
            raise self.error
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
        if self.error:
            raise self.error
        return f"regen:{document_id}:abc12345"


class TestStudySetValidationPolicy:
    """Functional tests for the validated flashcards usage policy."""

    def test_zero_approved_cards_triggers_user_warning_and_draft_fallback(self):
        policy = study_set_policy(approved_count=0, page_count=5)
        assert policy.statuses == (ApprovalStatus.DRAFT,)
        assert policy.uses_unvalidated_flashcards is True
        assert policy.warning_audience == "user"
        assert policy.warning is not None
        assert "unvalidated" in policy.warning.lower()

    def test_zero_approved_cards_with_missing_page_count_still_warns_user(self):
        policy = study_set_policy(approved_count=0, page_count=None)
        assert policy.statuses == (ApprovalStatus.DRAFT,)
        assert policy.uses_unvalidated_flashcards is True
        assert policy.warning_audience == "user"

    @pytest.mark.parametrize(
        ("approved", "pages"),
        [(1, 1), (3, 2), (9, 5), (10, 59)],
    )
    def test_approved_below_two_per_page_warns_student(self, approved, pages):
        policy = study_set_policy(approved_count=approved, page_count=pages)
        assert policy.statuses == (ApprovalStatus.APPROVED, ApprovalStatus.DRAFT)
        assert policy.uses_unvalidated_flashcards is True
        assert policy.warning_audience == "student"
        assert str(approved) in (policy.warning or "")
        assert str(pages * 2) in (policy.warning or "")

    @pytest.mark.parametrize(
        ("approved", "pages"),
        [(2, 1), (4, 2), (10, 5), (12, 5), (1, None), (1, 0)],
    )
    def test_approved_meeting_threshold_has_no_warning_and_uses_only_approved(self, approved, pages):
        policy = study_set_policy(approved_count=approved, page_count=pages)
        assert policy.statuses == (ApprovalStatus.APPROVED,)
        assert policy.uses_unvalidated_flashcards is False
        assert policy.warning is None
        assert policy.warning_audience is None


class TestValidationStateComputation:
    """Functional tests for mapping flashcard counts to validator dashboard states."""

    def test_no_flashcards_state(self):
        assert compute_validation_state(0, 0, 10) == ("NO_FLASHCARDS", None)

    def test_unvalidated_state(self):
        state, warning = compute_validation_state(10, 0, 5)
        assert state == "UNVALIDATED"
        assert warning is not None

    def test_insufficient_state(self):
        state, warning = compute_validation_state(10, 4, 5)
        assert state == "INSUFFICIENT"
        assert warning is not None

    def test_validated_state(self):
        state, warning = compute_validation_state(10, 10, 5)
        assert state == "VALIDATED"
        assert warning is None


class TestMaterialsServiceValidationAndRegeneration:
    """Functional tests for MaterialsService CRUD, validation, and >50% regeneration."""

    def test_save_load_and_delete_study_material_round_trip(self):
        repo = InMemoryStudyMaterialRepository()
        service = MaterialsService(repo)
        doc_id = uuid4()
        card = SimpleNamespace(
            id=uuid4(),
            document_id=doc_id,
            question="What is HTTP?",
            answer="Hypertext Transfer Protocol",
            status=ApprovalStatus.DRAFT,
            validated_by=None,
            validated_at=None,
            citations=[],
        )
        citation = SimpleNamespace(id=uuid4(), page_number=1, source_excerpt="HTTP overview")

        _run_sync(service.save_study_material(doc_id, "Summary text", citation, [card]))

        assert _run_sync(service.load_summary(doc_id)) == ("Summary text", citation)
        assert _run_sync(service.load_flashcards(doc_id)) == [card]
        assert _run_sync(service.load_flashcard(card.id)) is card

        _run_sync(service.delete_for_document(doc_id))

        assert doc_id in repo.deleted_docs
        assert _run_sync(service.load_summary(doc_id)) is None
        assert _run_sync(service.load_flashcards(doc_id)) == []
        assert _run_sync(service.load_flashcard(card.id)) is None

    def test_validate_flashcard_approve_and_reject_transitions(self):
        repo = InMemoryStudyMaterialRepository()
        service = MaterialsService(repo)
        doc_id, validator_id = uuid4(), uuid4()
        card = SimpleNamespace(
            id=uuid4(),
            document_id=doc_id,
            question="Q1?",
            answer="A1.",
            status=ApprovalStatus.DRAFT,
            validated_by=None,
            validated_at=None,
            citations=[],
        )
        repo.save_study_material(doc_id, "S", None, [card])

        approved = _run_sync(
            service.validate_flashcard(doc_id, card.id, ApprovalStatus.APPROVED, validator_id, UserRole.VALIDATOR)
        )
        assert approved.status == ApprovalStatus.APPROVED
        assert approved.validated_by == validator_id
        assert approved.validated_at is not None

        rejected = _run_sync(
            service.validate_flashcard(doc_id, card.id, ApprovalStatus.REJECTED, validator_id, UserRole.VALIDATOR)
        )
        assert rejected.status == ApprovalStatus.REJECTED

    @pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.ADMIN, "guest"])
    def test_validate_flashcard_forbids_non_validators(self, role):
        service = MaterialsService(InMemoryStudyMaterialRepository())
        with pytest.raises(FlashcardValidationForbiddenError):
            _run_sync(service.validate_flashcard(uuid4(), uuid4(), ApprovalStatus.APPROVED, uuid4(), role))

    def test_validate_flashcard_rejects_draft_status(self):
        service = MaterialsService(InMemoryStudyMaterialRepository())
        with pytest.raises(FlashcardValidationStatusError):
            _run_sync(
                service.validate_flashcard(uuid4(), uuid4(), ApprovalStatus.DRAFT, uuid4(), UserRole.VALIDATOR)
            )

    def test_validate_flashcard_raises_not_found_for_missing_or_wrong_document(self):
        repo = InMemoryStudyMaterialRepository()
        service = MaterialsService(repo)
        doc_id = uuid4()
        card = SimpleNamespace(
            id=uuid4(),
            document_id=doc_id,
            question="Q?",
            answer="A.",
            status=ApprovalStatus.DRAFT,
            validated_by=None,
            validated_at=None,
            citations=[],
        )
        repo.save_study_material(doc_id, "S", None, [card])

        with pytest.raises(FlashcardNotFoundError):
            _run_sync(
                service.validate_flashcard(uuid4(), card.id, ApprovalStatus.APPROVED, uuid4(), UserRole.VALIDATOR)
            )

    @pytest.mark.parametrize(
        ("total", "rejected", "expected"),
        [
            (0, 0, False),
            (1, 0, False),
            (1, 1, True),
            (2, 1, False),
            (2, 2, True),
            (10, 5, False),
            (10, 6, True),
            (9, 4, False),
            (9, 5, True),
        ],
    )
    def test_should_regenerate_flashcards_strictly_over_50_percent(self, total, rejected, expected):
        assert should_regenerate_flashcards(total, rejected) is expected

    def test_request_regeneration_enqueues_job_with_preserve_approved(self):
        repo = InMemoryStudyMaterialRepository(total_cards=10, rejected_count=6)
        queue = RecordingJobQueue()
        service = MaterialsService(repo)
        doc_id, validator_id = uuid4(), uuid4()

        job_id = _run_sync(service.request_regeneration(doc_id, validator_id, queue))

        assert job_id.startswith(f"regen:{doc_id}:")
        assert repo.queued_docs == [doc_id]
        assert queue.calls == [
            ("generate_study_material_task", (str(doc_id), str(validator_id), None, None, True, True), job_id)
        ]

    def test_request_regeneration_rejects_at_50_percent_or_below(self):
        repo = InMemoryStudyMaterialRepository(total_cards=10, rejected_count=5)
        queue = RecordingJobQueue()
        service = MaterialsService(repo)

        with pytest.raises(RegenerationNotEligibleError):
            _run_sync(service.request_regeneration(uuid4(), uuid4(), queue))
        assert queue.calls == []

    def test_request_regeneration_fails_when_queue_missing(self):
        repo = InMemoryStudyMaterialRepository(total_cards=10, rejected_count=7)
        service = MaterialsService(repo)

        with pytest.raises(RegenerationUnavailableError):
            _run_sync(service.request_regeneration(uuid4(), uuid4(), None))

    def test_request_regeneration_fails_when_document_already_queued_or_empty(self):
        repo = InMemoryStudyMaterialRepository(total_cards=10, rejected_count=7, can_queue=False)
        service = MaterialsService(repo)

        with pytest.raises(RegenerationNotEligibleError):
            _run_sync(service.request_regeneration(uuid4(), uuid4(), RecordingJobQueue()))

    def test_request_regeneration_reverts_document_status_on_broker_error(self):
        repo = InMemoryStudyMaterialRepository(total_cards=10, rejected_count=8)
        service = MaterialsService(repo)
        doc_id = uuid4()

        with pytest.raises(RegenerationUnavailableError):
            _run_sync(service.request_regeneration(doc_id, uuid4(), RecordingJobQueue(should_fail=True)))

        assert repo.reset_calls == [(doc_id, ProcessingStatus.COMPLETED)]


class TestValidatorRoutes:
    """Functional tests for all FastAPI route handlers in app.modules.validator.routes."""

    @pytest.mark.parametrize("role", ["student", "admin", "unknown"])
    def test_require_validator_rejects_non_validators(self, role):
        with pytest.raises(HTTPException) as exc:
            require_validator(CurrentUser(uuid4(), role))
        assert exc.value.status_code == 403

    def test_require_validator_accepts_validator(self):
        user = CurrentUser(uuid4(), "validator")
        assert require_validator(user) is user

    def test_overview_documents_detail_and_students_happy_paths(self):
        validator = CurrentUser(uuid4(), "validator")
        svc = StubValidatorService()
        doc_id = uuid4()

        overview = get_overview(validator=validator, service=svc)
        assert overview.total_documents == 3

        docs = list_documents(assigned_only=True, validator=validator, service=svc)
        assert len(docs) == 1
        assert docs[0].is_assigned_student is True

        detail = get_document_detail(document_id=doc_id, validator=validator, service=svc)
        assert detail.id == doc_id
        assert len(detail.flashcards) == 1

        students = list_students(validator=validator, service=svc)
        assert len(students) == 1

        student_id = uuid4()
        assigned = assign_student(student_id=student_id, validator=validator, service=svc)
        assert assigned.id == student_id

        unassign_student(student_id=student_id, validator=validator, service=svc)
        assert svc.unassigned_pairs == [(validator.id, student_id)]

    def test_validator_routes_map_domain_errors_to_http_status_codes(self):
        validator = CurrentUser(uuid4(), "validator")
        not_found_svc = StubValidatorService(raise_not_found=True)
        conflict_svc = StubValidatorService(raise_conflict=True)

        with pytest.raises(HTTPException) as exc:
            get_document_detail(document_id=uuid4(), validator=validator, service=not_found_svc)
        assert exc.value.status_code == 404

        with pytest.raises(HTTPException) as exc:
            assign_student(student_id=uuid4(), validator=validator, service=not_found_svc)
        assert exc.value.status_code == 404

        with pytest.raises(HTTPException) as exc:
            assign_student(student_id=uuid4(), validator=validator, service=conflict_svc)
        assert exc.value.status_code == 409

        with pytest.raises(HTTPException) as exc:
            unassign_student(student_id=uuid4(), validator=validator, service=not_found_svc)
        assert exc.value.status_code == 404

    @pytest.mark.parametrize(
        ("error", "expected_status"),
        [
            (FlashcardValidationForbiddenError("forbidden"), 403),
            (FlashcardValidationStatusError("bad status"), 422),
            (FlashcardNotFoundError("missing"), 404),
        ],
    )
    def test_validate_document_flashcard_maps_errors(self, error, expected_status):
        validator = CurrentUser(uuid4(), "validator")
        with pytest.raises(HTTPException) as exc:
            _run_sync(
                validate_document_flashcard(
                    document_id=uuid4(),
                    flashcard_id=uuid4(),
                    body=FlashcardValidationRequest(status="APPROVED"),
                    validator=validator,
                    materials_service=StubMaterialsService(error=error),
                )
            )
        assert exc.value.status_code == expected_status

    def test_regenerate_document_flashcards_success_and_error_mappings(self):
        validator = CurrentUser(uuid4(), "validator")
        doc_id = uuid4()
        fake_request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(job_queue=None)))

        res = _run_sync(
            regenerate_document_flashcards(
                document_id=doc_id,
                request=fake_request,
                validator=validator,
                materials_service=StubMaterialsService(),
            )
        )
        assert res.document_id == doc_id
        assert res.status == ProcessingStatus.QUEUED

        for err, expected_code in [
            (RegenerationNotEligibleError("not eligible"), 409),
            (RegenerationUnavailableError("unavailable"), 503),
        ]:
            with pytest.raises(HTTPException) as exc:
                _run_sync(
                    regenerate_document_flashcards(
                        document_id=doc_id,
                        request=fake_request,
                        validator=validator,
                        materials_service=StubMaterialsService(error=err),
                    )
                )
            assert exc.value.status_code == expected_code


class TestMaterialsRoutes:
    """Functional tests for app.modules.materials.routes access control and endpoints."""

    def test_check_document_access_allows_validator_admin_and_owner(self):
        class FakeScalarResult:
            def __init__(self, value):
                self._value = value

            def scalar(self):
                return self._value

        class FakeDB:
            def __init__(self, value):
                self._value = value

            def execute(self, stmt, params):
                return FakeScalarResult(self._value)

        doc_id = uuid4()
        check_document_access(doc_id, CurrentUser(uuid4(), "validator"), FakeDB(None))
        check_document_access(doc_id, CurrentUser(uuid4(), "admin"), FakeDB(None))
        check_document_access(doc_id, CurrentUser(uuid4(), "student"), FakeDB(1))

        with pytest.raises(HTTPException) as exc:
            check_document_access(doc_id, CurrentUser(uuid4(), "student"), FakeDB(None))
        assert exc.value.status_code == 404

    def test_get_summary_flashcards_and_single_flashcard_endpoints(self):
        validator = CurrentUser(uuid4(), "validator")
        doc_id = uuid4()
        citation = SimpleNamespace(id=uuid4(), page_number=1, source_excerpt="Excerpt")
        card = SimpleNamespace(
            id=uuid4(),
            document_id=doc_id,
            question="Q?",
            answer="A.",
            status=ApprovalStatus.APPROVED,
            validated_by=validator.id,
            validated_at=datetime.now(UTC),
            citations=[citation],
        )

        summary_res = _run_sync(
            get_summary(
                document_id=doc_id,
                service=StubMaterialsService(summary=("Summary text", citation)),
                user=validator,
                db=None,
            )
        )
        assert summary_res.summary == "Summary text"

        with pytest.raises(HTTPException) as exc:
            _run_sync(
                get_summary(
                    document_id=doc_id,
                    service=StubMaterialsService(summary=None),
                    user=validator,
                    db=None,
                )
            )
        assert exc.value.status_code == 404

        cards_res = _run_sync(
            get_flashcards(
                document_id=doc_id,
                service=StubMaterialsService(flashcards=[card]),
                user=validator,
                db=None,
            )
        )
        assert len(cards_res) == 1
        assert cards_res[0].status == "APPROVED"

        single_res = _run_sync(
            get_flashcard(
                flashcard_id=card.id,
                service=StubMaterialsService(card=card),
                user=validator,
                db=None,
            )
        )
        assert single_res.id == card.id

        with pytest.raises(HTTPException) as exc:
            _run_sync(
                get_flashcard(
                    flashcard_id=uuid4(),
                    service=StubMaterialsService(card=None),
                    user=validator,
                    db=None,
                )
            )
        assert exc.value.status_code == 404

        with pytest.raises(HTTPException) as exc:
            _run_sync(
                get_flashcard(
                    flashcard_id=uuid4(),
                    service=StubMaterialsService(error=FlashcardNotFoundError("not found")),
                    user=validator,
                    db=None,
                )
            )
        assert exc.value.status_code == 404

    def test_materials_validate_flashcard_route_success_and_errors(self):
        doc_id, card_id = uuid4(), uuid4()
        student = CurrentUser(uuid4(), "student")
        validator = CurrentUser(uuid4(), "validator")

        with pytest.raises(HTTPException) as exc:
            _run_sync(
                validate_flashcard(
                    document_id=doc_id,
                    flashcard_id=card_id,
                    body=FlashcardValidationRequest(status="APPROVED"),
                    service=StubMaterialsService(),
                    user=student,
                )
            )
        assert exc.value.status_code == 403

        ok = _run_sync(
            validate_flashcard(
                document_id=doc_id,
                flashcard_id=card_id,
                body=FlashcardValidationRequest(status="REJECTED"),
                service=StubMaterialsService(),
                user=validator,
            )
        )
        assert ok.status == "REJECTED"

        for err, code in [
            (FlashcardValidationForbiddenError("no"), 403),
            (FlashcardValidationStatusError("bad"), 422),
            (FlashcardNotFoundError("missing"), 404),
        ]:
            with pytest.raises(HTTPException) as exc:
                _run_sync(
                    validate_flashcard(
                        document_id=doc_id,
                        flashcard_id=card_id,
                        body=FlashcardValidationRequest(status="APPROVED"),
                        service=StubMaterialsService(error=err),
                        user=validator,
                    )
                )
            assert exc.value.status_code == code
