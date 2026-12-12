import asyncio
import logging
import re
from typing import Optional
from uuid import UUID, uuid4

from app.models.documents import Document
from app.models.enums import ProcessingStatus
from app.models.learning import Citation, Flashcard
from app.modules.documents.document_repository import DocumentRepository
from app.modules.generation.exceptions import DocumentNotFoundError
from app.modules.generation.generation_cache import GenerationCache
from app.modules.generation.groq_client import GroqStudyMaterialClient
from app.modules.generation.constants import (
    DEFAULT_PAGE_SPAN,
    MAX_SOURCE_CHARS,
    PROMPT_VERSION,
)
from app.modules.generation.exceptions import (
    AiGenerationError,
    PageSelectionError,
)
from app.modules.generation.llm_client import (
    GeneratedStudyMaterial,
    StudyMaterialGenerator,
)
from app.modules.materials.materials_repository import StudyMaterialRepository

logger = logging.getLogger(__name__)

_PAGE_MARKER_RE = re.compile(r"(?m)^---\s*Page\s+(\d+)\s*---\s*$")


class GenerationService:
    """Application service for generating summaries and flashcards from document pages."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        study_material_repository: StudyMaterialRepository,
        llm_client: StudyMaterialGenerator | None = None,
        cache: GenerationCache | None = None,
    ) -> None:
        self.document_repository = document_repository
        self.study_material_repository = study_material_repository
        self.llm_client: StudyMaterialGenerator = llm_client or GroqStudyMaterialClient()
        self.cache = cache or GenerationCache()

    def _load_document(self, document_id: UUID) -> Document:
        document = self.document_repository.find_by_id(document_id)
        if document is None:
            raise DocumentNotFoundError(f"Document with ID {document_id} was not found.")
        return document

    async def generate_for_document(
        self,
        document_id: UUID,
        user_id: UUID | None = None,
        start_page: int | None = None,
        end_page: int | None = None,
        force_regenerate: bool = False,
        preserve_approved: bool = False,
    ) -> Document:
        from_page = start_page if start_page is not None else 1
        return await self.generate_study_material(
            document_id=document_id,
            from_page=from_page,
            to_page=end_page,
            force_regenerate=force_regenerate,
            preserve_approved=preserve_approved,
        )

    async def generate_study_material(
        self,
        document_id: UUID,
        from_page: int = 1,
        to_page: Optional[int] = None,
        force_regenerate: bool = False,
        preserve_approved: bool = False,
    ) -> Document:
        document = self._load_document(document_id)
        resolved_start, resolved_end, source_text = self._select_source_text(
            document, from_page, to_page
        )
        content_sha256 = (
            getattr(document, "sha256", None)
            or GenerationCache.compute_content_sha256(source_text)
        )

        try:
            generated: GeneratedStudyMaterial | None = None
            if not force_regenerate:
                generated = await self.cache.get(
                    content_sha256=content_sha256,
                    start_page=resolved_start,
                    end_page=resolved_end,
                    prompt_version=PROMPT_VERSION,
                )

            if generated is None:
                generated = await asyncio.to_thread(
                    self.llm_client.generate_study_material,
                    source_text,
                )
                await self.cache.set(
                    content_sha256=content_sha256,
                    start_page=resolved_start,
                    end_page=resolved_end,
                    prompt_version=PROMPT_VERSION,
                    material=generated,
                )

            flashcards = [
                Flashcard(
                    document_id=document.id,
                    question=card.question,
                    answer=card.answer,
                    citations=[Citation(**c.model_dump()) for c in card.citations],
                )
                for card in generated.flashcards
            ]
        except Exception as exc:
            logger.exception(
                "AI study-material generation failed for document %s", document_id
            )
            if hasattr(document, "status"):
                document.status = ProcessingStatus.FAILED
            if hasattr(document, "error_message"):
                document.error_message = str(exc)
            self.document_repository.save(document)
            self.document_repository.commit()
            raise AiGenerationError(
                f"Could not generate study material for '{document.filename}'."
            ) from exc

        summary_citation = Citation(**generated.summary_citation.model_dump())
        if summary_citation.id is None:
            summary_citation.id = uuid4()

        document.summary = generated.summary
        document.summary_citation = summary_citation
        document.flashcards = flashcards
        if hasattr(document, "status"):
            document.status = ProcessingStatus.COMPLETED
        if hasattr(document, "error_message"):
            document.error_message = None

        self.document_repository.save(document)
        self.study_material_repository.save_study_material(
            document.id,
            document.summary,
            document.summary_citation,
            flashcards,
            preserve_approved=preserve_approved,
        )
        self.document_repository.commit()
        return document

    @staticmethod
    def _extract_pages(document: Document) -> list[str]:
        raw_text = (getattr(document, "text", None) or "").strip()
        if not raw_text:
            return []

        parts = _PAGE_MARKER_RE.split(raw_text)
        if len(parts) >= 3:
            pages_by_num: dict[int, str] = {}
            max_page_num = 0
            for idx in range(1, len(parts) - 1, 2):
                page_num = int(parts[idx])
                page_body = parts[idx + 1].strip()
                pages_by_num[page_num] = page_body
                if page_num > max_page_num:
                    max_page_num = page_num

            total_pages = max(max_page_num, getattr(document, "page_count", None) or 0)
            return [pages_by_num.get(p, "") for p in range(1, total_pages + 1)]

        return [raw_text]

    def _select_source_text(
        self,
        document: Document,
        from_page: int,
        to_page: Optional[int],
    ) -> tuple[int, int, str]:
        pages = self._extract_pages(document)
        if not pages:
            raise PageSelectionError(
                f"Document '{document.filename}' has no extracted text. Process it first."
            )

        page_count = len(pages)
        if from_page < 1:
            raise PageSelectionError("from_page must be at least 1.")
        resolved_to_page = (
            to_page
            if to_page is not None
            else min(from_page + DEFAULT_PAGE_SPAN - 1, page_count)
        )
        if resolved_to_page < from_page:
            raise PageSelectionError(
                "to_page must be greater than or equal to from_page."
            )
        if from_page > page_count or resolved_to_page > page_count:
            raise PageSelectionError(
                f"Page range {from_page}-{resolved_to_page} is outside the document's {page_count} pages."
            )

        selected = [
            f"--- Page {page_number} ---\n{pages[page_number - 1]}"
            for page_number in range(from_page, resolved_to_page + 1)
            if pages[page_number - 1].strip()
        ]
        if not selected:
            raise PageSelectionError(
                f"No readable text found in pages {from_page}-{resolved_to_page}."
            )

        source_text = "\n\n".join(selected)
        if len(source_text) > MAX_SOURCE_CHARS:
            raise PageSelectionError(
                f"Selected pages contain {len(source_text)} characters; "
                f"choose fewer pages (maximum {MAX_SOURCE_CHARS} characters)."
            )
        return from_page, resolved_to_page, source_text
