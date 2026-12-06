from typing import List, Optional, Tuple
from uuid import UUID

from redis.asyncio import Redis

from app.core.aspects.cache import cached, invalidate
from app.core.config import settings
from app.modules.materials.materials_repository import StudyMaterialRepository
from app.models.enums import ApprovalStatus, UserRole
from app.modules.materials.exceptions import FlashcardNotFoundError


class FlashcardValidationForbiddenError(Exception):
    pass


class FlashcardValidationStatusError(Exception):
    pass


class MaterialsService:
    """Domain/application service managing persisted summaries and flashcards."""

    def __init__(
        self,
        repository: StudyMaterialRepository,
        redis: Redis | None = None,
    ) -> None:
        self.repository = repository
        self.redis = redis

    @invalidate("materials:doc:{document_id}:*", redis_attr="redis")
    async def save_study_material(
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

    @invalidate("materials:doc:{document_id}:*", redis_attr="redis")
    async def delete_for_document(self, document_id: UUID) -> None:
        self.repository.delete_for_document(document_id)

    @cached(
        prefix="materials",
        ttl=settings.CACHE_MATERIALS_TTL,
        key_builder=lambda self, document_id: f"doc:{document_id}:summary",
        redis_attr="redis",
    )
    async def load_summary(self, document_id: UUID) -> Optional[Tuple[str, object]]:
        return self.repository.find_summary(document_id)

    @cached(
        prefix="materials",
        ttl=settings.CACHE_MATERIALS_TTL,
        key_builder=lambda self, document_id: f"doc:{document_id}:flashcards",
        redis_attr="redis",
    )
    async def load_flashcards(self, document_id: UUID) -> List:
        return self.repository.find_flashcards(document_id)

    @cached(
        prefix="materials",
        ttl=settings.CACHE_MATERIALS_TTL,
        key_builder=lambda self, flashcard_id: f"flashcard:{flashcard_id}",
        redis_attr="redis",
    )
    async def load_flashcard(self, flashcard_id: UUID):
        return self.repository.find_flashcard_by_id(flashcard_id)

    @invalidate(["materials:doc:{document_id}:*", "materials:flashcard:{flashcard_id}"], redis_attr="redis")
    async def validate_flashcard(
        self, document_id: UUID, flashcard_id: UUID, status: ApprovalStatus,
        validator_id: UUID, validator_role: str,
    ):
        if validator_role != UserRole.VALIDATOR:
            raise FlashcardValidationForbiddenError("Only validators can validate flashcards.")
        if status not in (ApprovalStatus.APPROVED, ApprovalStatus.REJECTED):
            raise FlashcardValidationStatusError("Status must be approved or rejected.")
        flashcard = self.repository.update_flashcard_validation(
            document_id, flashcard_id, status, validator_id,
        )
        if flashcard is None:
            raise FlashcardNotFoundError("Flashcard not found.")
        return flashcard
