import logging
from typing import Any, List, Optional, Tuple
from uuid import UUID, uuid4

from redis.asyncio import Redis

from app.core.aspects.cache import cached, invalidate
from app.core.config import settings
from app.models.enums import ApprovalStatus, ProcessingStatus, UserRole
from app.modules.materials.exceptions import FlashcardNotFoundError
from app.modules.materials.materials_repository import StudyMaterialRepository

logger = logging.getLogger(__name__)


def should_regenerate_flashcards(total_cards: int, rejected_count: int) -> bool:
    """Return True when strictly more than 50% of flashcards are rejected."""
    return total_cards > 0 and rejected_count * 2 > total_cards


class FlashcardValidationForbiddenError(Exception):
    pass


class FlashcardValidationStatusError(Exception):
    pass


class RegenerationNotEligibleError(Exception):
    pass


class RegenerationUnavailableError(Exception):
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

    async def request_regeneration(
        self,
        document_id: UUID,
        triggered_by_user_id: UUID,
        job_queue: Any | None,
    ) -> str:
        """Enqueue AI regeneration preserving approved cards when > 50% are rejected."""
        total_cards, rejected_count = self.repository.count_flashcard_statuses(document_id)
        if not should_regenerate_flashcards(total_cards, rejected_count):
            raise RegenerationNotEligibleError(
                "Regeneration requires strictly more than 50% of flashcards to be rejected."
            )

        if job_queue is None:
            raise RegenerationUnavailableError("Background regeneration queue is unavailable.")

        if not self.repository.mark_document_queued_for_regeneration(document_id):
            raise RegenerationNotEligibleError(
                "Document is already regenerating or has no extracted text."
            )

        job_id = f"regen:{document_id}:{uuid4().hex[:8]}"
        try:
            await job_queue.enqueue(
                "generate_study_material_task",
                str(document_id),
                str(triggered_by_user_id),
                None,
                None,
                True,
                True,
                job_id=job_id,
            )
        except Exception as exc:
            logger.exception(
                "Failed to enqueue regeneration job for document %s; reverting status.",
                document_id,
            )
            self.repository.reset_document_status(document_id, ProcessingStatus.COMPLETED)
            raise RegenerationUnavailableError(
                "Could not enqueue AI regeneration job."
            ) from exc

        logger.info(
            "Enqueued validator regeneration for document %s (%s/%s rejected, job_id=%s).",
            document_id,
            rejected_count,
            total_cards,
            job_id,
        )
        return job_id