from typing import List, Optional, Tuple
from uuid import UUID

from app.modules.materials.materials_repository import StudyMaterialRepository


class MaterialsService:
    """Domain/application service managing persisted summaries and flashcards."""

    def __init__(self, repository: StudyMaterialRepository) -> None:
        self.repository = repository

    def save_study_material(
        self,
        document_id: UUID,
        summary: str,
        summary_citation,
        flashcards: List,
    ) -> None:
        self.repository.save_study_material(
            document_id,
            summary,
            summary_citation,
            flashcards,
        )

    def delete_for_document(self, document_id: UUID) -> None:
        self.repository.delete_for_document(document_id)

    def load_summary(self, document_id: UUID) -> Optional[Tuple[str, object]]:
        return self.repository.find_summary(document_id)

    def load_flashcards(self, document_id: UUID) -> List:
        return self.repository.find_flashcards(document_id)

    def load_flashcard(self, flashcard_id: UUID):
        return self.repository.find_flashcard_by_id(flashcard_id)