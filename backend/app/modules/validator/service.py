from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.documents import Document, DocumentProcessingSummary
from app.models.enums import ApprovalStatus, MentorshipStatus, UserRole
from app.models.learning import Flashcard
from app.models.users import StudentValidator, User
from app.modules.fsrs.quiz_service import study_set_policy
from app.modules.validator.schemas import (
    ValidationState,
    ValidatorCitationItem,
    ValidatorDashboardOverview,
    ValidatorDocumentDetail,
    ValidatorDocumentSummary,
    ValidatorFlashcardItem,
    ValidatorStudentItem,
)


class ValidatorNotFoundError(Exception):
    pass


class ValidatorConflictError(Exception):
    pass


def compute_validation_state(
    total_flashcards: int,
    approved_count: int,
    page_count: int | None,
) -> tuple[ValidationState, str | None]:
    """Map document flashcard approval counts onto validation state and student warning."""
    if total_flashcards == 0:
        return "NO_FLASHCARDS", None
    policy = study_set_policy(approved_count, page_count)
    if approved_count == 0:
        return "UNVALIDATED", policy.warning
    if policy.warning is not None:
        return "INSUFFICIENT", policy.warning
    return "VALIDATED", None


class ValidatorService:
    """Application service for validator document review, flashcard validation, and student links."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _active_student_ids(self, validator_id: UUID) -> set[UUID]:
        rows = self.db.scalars(
            select(StudentValidator.student_id).where(
                StudentValidator.validator_id == validator_id,
                StudentValidator.status == MentorshipStatus.ACTIVE,
            )
        ).all()
        return set(rows)

    def _flashcard_counts_by_document(self) -> dict[UUID, dict[ApprovalStatus, int]]:
        rows = self.db.execute(
            select(Flashcard.document_id, Flashcard.status, func.count())
            .group_by(Flashcard.document_id, Flashcard.status)
        ).all()
        counts: dict[UUID, dict[ApprovalStatus, int]] = defaultdict(
            lambda: {
                ApprovalStatus.APPROVED: 0,
                ApprovalStatus.REJECTED: 0,
                ApprovalStatus.DRAFT: 0,
            }
        )
        for doc_id, card_status, total in rows:
            counts[doc_id][card_status] = int(total)
        return counts

    def _build_document_summary(
        self,
        doc: Document,
        student: User | None,
        counts: dict[ApprovalStatus, int],
        assigned_students: set[UUID],
    ) -> ValidatorDocumentSummary:
        approved = counts.get(ApprovalStatus.APPROVED, 0)
        rejected = counts.get(ApprovalStatus.REJECTED, 0)
        draft = counts.get(ApprovalStatus.DRAFT, 0)
        total = approved + rejected + draft
        validation_state, policy_warning = compute_validation_state(
            total_flashcards=total,
            approved_count=approved,
            page_count=doc.page_count,
        )
        return ValidatorDocumentSummary(
            id=doc.id,
            title=doc.title or doc.filename,
            filename=doc.filename,
            status=doc.status,
            page_count=doc.page_count,
            uploaded_at=doc.uploaded_at,
            student_id=doc.student_id,
            student_name=student.full_name if student else None,
            student_email=student.email if student else None,
            managed_by_validator_id=doc.managed_by_validator_id,
            is_assigned_student=(
                doc.student_id in assigned_students
                or doc.managed_by_validator_id is not None
            ),
            total_flashcards=total,
            approved_count=approved,
            rejected_count=rejected,
            draft_count=draft,
            recommended_approved_count=(doc.page_count or 0) * 2,
            validation_state=validation_state,
            policy_warning=policy_warning,
        )

    def list_documents(
        self,
        validator_id: UUID,
        *,
        assigned_only: bool = False,
    ) -> list[ValidatorDocumentSummary]:
        assigned_students = self._active_student_ids(validator_id)
        counts_map = self._flashcard_counts_by_document()
        stmt = (
            select(Document, User)
            .join(User, User.id == Document.student_id)
            .order_by(Document.uploaded_at.desc())
        )
        if assigned_only:
            stmt = stmt.where(
                (Document.student_id.in_(assigned_students))
                | (Document.managed_by_validator_id == validator_id)
            )
        rows = self.db.execute(stmt).all()
        return [
            self._build_document_summary(
                doc=doc,
                student=student,
                counts=counts_map[doc.id],
                assigned_students=assigned_students,
            )
            for doc, student in rows
        ]

    def get_overview(self, validator_id: UUID) -> ValidatorDashboardOverview:
        docs = self.list_documents(validator_id)
        assigned_students = self._active_student_ids(validator_id)
        return ValidatorDashboardOverview(
            total_documents=len(docs),
            unvalidated_documents=sum(1 for d in docs if d.validation_state == "UNVALIDATED"),
            insufficient_documents=sum(1 for d in docs if d.validation_state == "INSUFFICIENT"),
            validated_documents=sum(1 for d in docs if d.validation_state == "VALIDATED"),
            pending_flashcards=sum(d.draft_count for d in docs),
            approved_flashcards=sum(d.approved_count for d in docs),
            rejected_flashcards=sum(d.rejected_count for d in docs),
            assigned_students=len(assigned_students),
        )

    def get_document_detail(self, validator_id: UUID, document_id: UUID) -> ValidatorDocumentDetail:
        row = self.db.execute(
            select(Document, User)
            .join(User, User.id == Document.student_id)
            .where(Document.id == document_id)
        ).one_or_none()
        if row is None:
            raise ValidatorNotFoundError(f"Document {document_id} not found.")
        doc, student = row

        flashcards_orm = self.db.scalars(
            select(Flashcard)
            .where(Flashcard.document_id == document_id)
            .options(selectinload(Flashcard.citations))
            .order_by(Flashcard.created_at.asc(), Flashcard.id.asc())
        ).all()

        validator_ids = {fc.validated_by for fc in flashcards_orm if fc.validated_by is not None}
        validator_names: dict[UUID, str | None] = {}
        if validator_ids:
            for uid, full_name, email in self.db.execute(
                select(User.id, User.full_name, User.email).where(User.id.in_(validator_ids))
            ).all():
                validator_names[uid] = full_name or email

        counts = {
            ApprovalStatus.APPROVED: sum(1 for fc in flashcards_orm if fc.status == ApprovalStatus.APPROVED),
            ApprovalStatus.REJECTED: sum(1 for fc in flashcards_orm if fc.status == ApprovalStatus.REJECTED),
            ApprovalStatus.DRAFT: sum(1 for fc in flashcards_orm if fc.status == ApprovalStatus.DRAFT),
        }
        assigned_students = self._active_student_ids(validator_id)
        base = self._build_document_summary(
            doc=doc,
            student=student,
            counts=counts,
            assigned_students=assigned_students,
        )

        summary_row = self.db.get(DocumentProcessingSummary, document_id)
        summary_text = summary_row.content if summary_row else None
        summary_citation = (
            ValidatorCitationItem(
                id=summary_row.citation_id,
                page_number=summary_row.citation_page_number,
                source_excerpt=summary_row.citation_source_excerpt,
            )
            if summary_row
            else None
        )

        flashcard_items = [
            ValidatorFlashcardItem(
                id=fc.id,
                document_id=fc.document_id,
                question=fc.question,
                answer=fc.answer,
                status=fc.status,
                validated_by=fc.validated_by,
                validated_by_name=validator_names.get(fc.validated_by) if fc.validated_by else None,
                validated_at=fc.validated_at,
                citations=[
                    ValidatorCitationItem(
                        id=c.id,
                        page_number=c.page_number,
                        source_excerpt=c.source_excerpt,
                    )
                    for c in fc.citations
                ],
            )
            for fc in flashcards_orm
        ]

        return ValidatorDocumentDetail(
            **base.model_dump(),
            summary=summary_text,
            summary_citation=summary_citation,
            flashcards=flashcard_items,
        )

    def list_students(self, validator_id: UUID) -> list[ValidatorStudentItem]:
        students = self.db.scalars(
            select(User)
            .where(User.role == UserRole.STUDENT)
            .order_by(User.created_at.desc())
        ).all()

        links = {
            link.student_id: link.status
            for link in self.db.scalars(
                select(StudentValidator).where(StudentValidator.validator_id == validator_id)
            ).all()
        }

        docs = self.list_documents(validator_id)
        docs_by_student: dict[UUID, list[ValidatorDocumentSummary]] = defaultdict(list)
        for doc in docs:
            docs_by_student[doc.student_id].append(doc)

        return [
            ValidatorStudentItem(
                id=student.id,
                full_name=student.full_name,
                email=student.email,
                status=student.status,
                mentorship_status=links.get(student.id),
                document_count=len(docs_by_student[student.id]),
                unvalidated_documents_count=sum(
                    1
                    for d in docs_by_student[student.id]
                    if d.validation_state in ("UNVALIDATED", "INSUFFICIENT")
                ),
            )
            for student in students
        ]

    def assign_student(self, validator_id: UUID, student_id: UUID) -> ValidatorStudentItem:
        if validator_id == student_id:
            raise ValidatorConflictError("Cannot assign yourself as a student.")
        student = self.db.get(User, student_id)
        if student is None or student.role != UserRole.STUDENT:
            raise ValidatorNotFoundError("Student account not found.")

        link = self.db.scalar(
            select(StudentValidator).where(
                StudentValidator.student_id == student_id,
                StudentValidator.validator_id == validator_id,
            )
        )
        now = datetime.now(UTC)
        if link is None:
            link = StudentValidator(
                student_id=student_id,
                validator_id=validator_id,
                status=MentorshipStatus.ACTIVE,
                initiated_by=validator_id,
                created_at=now,
                updated_at=now,
            )
            self.db.add(link)
        else:
            link.status = MentorshipStatus.ACTIVE
            link.updated_at = now
        self.db.commit()

        docs = [d for d in self.list_documents(validator_id) if d.student_id == student_id]
        return ValidatorStudentItem(
            id=student.id,
            full_name=student.full_name,
            email=student.email,
            status=student.status,
            mentorship_status=MentorshipStatus.ACTIVE,
            document_count=len(docs),
            unvalidated_documents_count=sum(
                1 for d in docs if d.validation_state in ("UNVALIDATED", "INSUFFICIENT")
            ),
        )

    def unassign_student(self, validator_id: UUID, student_id: UUID) -> None:
        link = self.db.scalar(
            select(StudentValidator).where(
                StudentValidator.student_id == student_id,
                StudentValidator.validator_id == validator_id,
            )
        )
        if link is None or link.status == MentorshipStatus.REMOVED:
            raise ValidatorNotFoundError("Student assignment not found.")
        link.status = MentorshipStatus.REMOVED
        link.updated_at = datetime.now(UTC)
        self.db.commit()
