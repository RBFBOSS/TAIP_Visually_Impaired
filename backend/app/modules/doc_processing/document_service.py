import logging
from typing import Callable, List, Optional, Tuple
from uuid import UUID

from .groq_client import GeneratedStudyMaterial, generate_study_material
from app.models.learning import Citation, Flashcard
from app.models.documents import Document
from app.models.enums import ProcessingStatus
from .document_repository import DocumentRepository
from .dependencies import read_pdf
from app.modules.materials.materials_repository import StudyMaterialRepository
from app.modules.doc_processing.helpers.exceptions import *
from app.modules.doc_processing.helpers.constants import *

logger = logging.getLogger(__name__)


class DocumentService:
    """Application service for uploading and processing documents."""

    def __init__(
        self,
        repository: DocumentRepository,
        studyMaterialRepository: StudyMaterialRepository,
        pdf_reader: Callable[[str, bytes], List[str]] = read_pdf,
        study_material_generator: Callable[[str], GeneratedStudyMaterial] = generate_study_material,
    ) -> None:
        self.repository = repository
        self.studyMaterialRepository = studyMaterialRepository
        self.pdf_reader = pdf_reader
        self.study_material_generator = study_material_generator

    def loadDocument(self, id: UUID) -> Document:
        document = self.repository.find_by_id(id)
        if document is None:
            raise DocumentNotFoundError(f"Document with ID {id} was not found.")
        return document

    def listDocuments(
        self, status: Optional[ProcessingStatus] = None
    ) -> List[Document]:
        """Returns all documents, optionally filtered by processing status."""
        documents = self.repository.find_all()
        if status is not None:
            documents = [document for document in documents if document.status == status]
        return documents

    def list_student_documents(
        self, student_id: UUID, status: Optional[ProcessingStatus] = None
    ) -> List[Document]:
        """Returns the student's documents, newest first, optionally filtered by status."""
        documents = self.repository.list_by_student(student_id)
        if status is not None:
            documents = [document for document in documents if document.status == status]
        return documents

    def load_student_document(self, student_id: UUID, document_id: UUID) -> Document:
        """Loads a document only when it belongs to the student."""
        document = self.loadDocument(document_id)
        if document.student_id != student_id:
            raise DocumentNotFoundError(f"Document with ID {document_id} was not found.")
        return document

    def deleteDocument(self, id: UUID) -> None:
        """Deletes a document or raises when the requested document is missing."""
        self.loadDocument(id)
        self.repository.delete(id)
        self.studyMaterialRepository.delete_for_document(id)

    def processDocument(self, id: UUID) -> Document:
        document = self.loadDocument(id)
        document.start_processing()
        self.repository.save(document)
        self.studyMaterialRepository.delete_for_document(document.id)

        try:
            pages = [page.strip() for page in self.pdf_reader(document.filename, document.content)]
            if not any(pages):
                raise PdfExtractionError(
                    f"No readable text found in '{document.filename}'."
                )
        except Exception as exc:
            document.fail()
            self.repository.save(document)
            if isinstance(exc, PdfExtractionError):
                raise
            raise PdfExtractionError(
                f"Could not read '{document.filename}' as a PDF."
            ) from exc

        document.complete(pages)
        self.repository.save(document)
        return document

    def generateStudyMaterial(
        self,
        id: UUID,
        fromPage: int = 1,
        toPage: Optional[int] = None,
    ) -> Document:
        document = self.loadDocument(id)
        source_text = self._select_source_text(document, fromPage, toPage)

        try:
            generated = self.study_material_generator(source_text)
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
            logger.exception("AI study-material generation failed for document %s", id)
            raise AiGenerationError(
                f"Could not generate study material for '{document.filename}'."
            ) from exc

        document.summary = generated.summary
        document.summary_citation = Citation(**generated.summary_citation.model_dump())
        document.flashcards = flashcards
        self.repository.save(document)
        self.studyMaterialRepository.save_study_material(
            document.id,
            document.summary,
            document.summary_citation,
            flashcards,
        )
        return document


    def _select_source_text(
        self,
        document: Document,
        fromPage: int,
        toPage: Optional[int],
    ) -> str:
        if not document.pages:
            raise PageSelectionError(
                f"Document '{document.filename}' has no extracted text. Process it first."
            )

        page_count = len(document.pages)
        if fromPage < 1:
            raise PageSelectionError("fromPage must be at least 1.")
        if toPage is None:
            toPage = min(fromPage + DEFAULT_PAGE_SPAN, page_count)
        if toPage < fromPage:
            raise PageSelectionError("toPage must be greater than or equal to fromPage.")
        if fromPage > page_count or toPage > page_count:
            raise PageSelectionError(
                f"Page range {fromPage}-{toPage} is outside the document's {page_count} pages."
            )

        selected = [
            f"--- Page {page_number} ---\n{document.pages[page_number - 1]}"
            for page_number in range(fromPage, toPage + 1)
            if document.pages[page_number - 1].strip()
        ]
        if not selected:
            raise PageSelectionError(
                f"No readable text found in pages {fromPage}-{toPage}."
            )

        source_text = "\n\n".join(selected)
        if len(source_text) > MAX_SOURCE_CHARS:
            raise PageSelectionError(
                f"Selected pages contain {len(source_text)} characters; "
                f"choose fewer pages (maximum {MAX_SOURCE_CHARS} characters)."
            )
        return source_text
