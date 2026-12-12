from datetime import UTC, datetime
from typing import List, Optional, Tuple
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models.learning import Citation, Flashcard
from app.models.documents import Document as DocumentORM, DocumentProcessingSummary as SummaryORM
from app.models.learning import Citation as CitationORM
from app.models.learning import Flashcard as FlashcardORM


class StudyMaterialRepository:
    """Saves the generated study material (summary and flashcards) in PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def save_study_material(
        self,
        document_id: UUID,
        summary: str,
        summary_citation: Citation,
        flashcards: List[Flashcard],
    ) -> None:
        """Updates study material without deleting flashcards referenced by review logs."""
        from app.models.reviews import ReviewLog as ReviewLogORM

        referenced_flashcard_ids = select(ReviewLogORM.flashcard_id).where(
            ReviewLogORM.flashcard_id.is_not(None)
        )
        self.db.execute(
            delete(FlashcardORM).where(
                FlashcardORM.document_id == document_id,
                FlashcardORM.id.not_in(referenced_flashcard_ids),
            )
        )
        self._save_summary(document_id, summary, summary_citation)

        existing_ids = set(
            self.db.scalars(
                select(FlashcardORM.id).where(FlashcardORM.document_id == document_id)
            ).all()
        )
        new_flashcards = [
            self._flashcard_to_orm(flashcard)
            for flashcard in flashcards
            if flashcard.id not in existing_ids
        ]
        if new_flashcards:
            self.db.add_all(new_flashcards)
        self.db.commit()
        
    def find_summary(self, document_id: UUID) -> Optional[Tuple[str, Citation]]:
        """Returns the (summary, citation) saved for a document, or None."""
        summary_orm = self.db.get(SummaryORM, document_id)
        if summary_orm is None:
            return None
        return (
            summary_orm.content,
            Citation(
                id=summary_orm.citation_id,
                page_number=summary_orm.citation_page_number,
                source_excerpt=summary_orm.citation_source_excerpt,
            ),
        )

    def find_flashcards(self, document_id: UUID) -> List[Flashcard]:
        """Returns the flashcards saved for a document, with their citations."""
        stmt = (
            select(FlashcardORM)
            .where(FlashcardORM.document_id == document_id)
            .options(selectinload(FlashcardORM.citations))
            .order_by(FlashcardORM.created_at.asc(), FlashcardORM.id.asc())
        )
        orm_flashcards = self.db.scalars(stmt).all()
        return [self._flashcard_to_domain(fc) for fc in orm_flashcards]

    def delete_for_document(self, document_id: UUID) -> None:
        """Deletes the summary and flashcards saved for one document."""
        self.db.execute(
            delete(FlashcardORM).where(FlashcardORM.document_id == document_id)
        )
        self.db.execute(
            delete(SummaryORM).where(SummaryORM.document_id == document_id)
        )
        self.db.commit()

    def _save_summary(
        self,
        document_id: UUID,
        summary: str,
        summary_citation: Citation,
    ) -> None:
        summary_orm = self.db.get(SummaryORM, document_id)
        if summary_orm is None:
            summary_orm = SummaryORM(document_id=document_id)
            self.db.add(summary_orm)
        summary_orm.content = summary
        summary_orm.citation_id = summary_citation.id or uuid4()
        summary_orm.citation_page_number = summary_citation.page_number
        summary_orm.citation_source_excerpt = summary_citation.source_excerpt

    def _flashcard_to_orm(self, flashcard: Flashcard) -> FlashcardORM:
        return FlashcardORM(
            id=flashcard.id,
            document_id=flashcard.document_id,
            question=flashcard.question,
            answer=flashcard.answer,
            citations=[
                CitationORM(
                    id=citation.id,
                    flashcard_id=flashcard.id,
                    page_number=citation.page_number,
                    source_excerpt=citation.source_excerpt,
                )
                for citation in flashcard.citations
            ],
        )

    def _flashcard_to_domain(self, orm_flashcard: FlashcardORM) -> Flashcard:
        return Flashcard(
            id=orm_flashcard.id,
            document_id=orm_flashcard.document_id,
            question=orm_flashcard.question,
            answer=orm_flashcard.answer,
            status=orm_flashcard.status,
            validated_by=orm_flashcard.validated_by,
            validated_at=orm_flashcard.validated_at,
            citations=[
                Citation(
                    id=citation.id,
                    page_number=citation.page_number,
                    source_excerpt=citation.source_excerpt,
                )
                for citation in orm_flashcard.citations
            ],
        )

    def find_flashcard_by_id(self, flashcard_id: UUID) -> Optional[Flashcard]:
        """Returns a single flashcard by id, with its citations, or None."""
        stmt = (
            select(FlashcardORM)
            .where(FlashcardORM.id == flashcard_id)
            .options(selectinload(FlashcardORM.citations))
        )
        orm_flashcard = self.db.scalar(stmt)
        if orm_flashcard is None:
            return None
        return self._flashcard_to_domain(orm_flashcard)

    def update_flashcard_validation(self, document_id, flashcard_id, status, validator_id):
        flashcard = self.db.scalar(
            select(FlashcardORM).where(
                FlashcardORM.id == flashcard_id,
                FlashcardORM.document_id == document_id,
            ).options(selectinload(FlashcardORM.citations))
        )
        if flashcard is None:
            return None
        flashcard.status = status
        flashcard.validated_by = validator_id
        flashcard.validated_at = datetime.now(UTC)
        document = self.db.get(DocumentORM, document_id)
        if document is not None and document.managed_by_validator_id is None:
            document.managed_by_validator_id = validator_id
        self.db.commit()
        return self._flashcard_to_domain(flashcard)

    def find_summary_by_document_id(self, document_id: UUID) -> Optional[Tuple[str, Citation]]:
        return self.find_summary(document_id)

    def find_flashcards_by_document_id(self, document_id: UUID) -> List[Flashcard]:
        return self.find_flashcards(document_id)
