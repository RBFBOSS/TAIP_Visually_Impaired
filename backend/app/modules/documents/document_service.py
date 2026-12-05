import logging
from typing import Callable, List, Optional
from uuid import UUID

from app.models.documents import Document
from app.models.enums import ProcessingStatus
from app.modules.documents.pdf_reader import read_pdf
from app.modules.documents.document_repository import DocumentRepository
from app.modules.documents.exceptions import PdfExtractionError
from app.modules.generation.exceptions import DocumentNotFoundError
from app.modules.materials.materials_repository import StudyMaterialRepository

logger = logging.getLogger(__name__)


class DocumentService:
    """Application service for loading, listing, deleting, and extracting text from documents."""

    def __init__(
        self,
        repository: DocumentRepository,
        study_material_repository: StudyMaterialRepository,
        pdf_reader: Callable[[str, bytes], List[str]] = read_pdf,
        storage_client: Optional[object] = None,
    ) -> None:
        self.repository = repository
        self.study_material_repository = study_material_repository
        self.pdf_reader = pdf_reader
        self.storage_client = storage_client

    def load_document(self, document_id: UUID) -> Document:
        document = self.repository.find_by_id(document_id)
        if document is None:
            raise DocumentNotFoundError(f"Document with ID {document_id} was not found.")
        return document

    async def get_file_url(
        self,
        student_id: UUID,
        document_id: UUID,
        expires_in: int = 3600,
    ) -> Optional[str]:
        """Returns a signed URL for the student's uploaded file in storage, if configured."""
        document = self.load_student_document(student_id, document_id)
        storage_path = getattr(document, "storage_path", "")
        if not storage_path or self.storage_client is None:
            return None

        if hasattr(self.storage_client, "create_signed_download_url"):
            return await self.storage_client.create_signed_download_url(
                storage_path=storage_path,
                expires_in_seconds=expires_in,
            )

        raw_client = getattr(self.storage_client, "_client", self.storage_client)
        signed = raw_client.storage.from_("course-materials").create_signed_url(
            storage_path, expires_in
        )
        if isinstance(signed, dict):
            return signed.get("signedURL") or signed.get("signed_url")
        return getattr(signed, "signed_url", None) or getattr(signed, "signedURL", None)

    def list_documents(
        self, status: Optional[ProcessingStatus] = None
    ) -> List[Document]:
        """Returns all documents, optionally filtered by processing status."""
        documents = self.repository.find_all()
        if status is not None:
            documents = [doc for doc in documents if doc.status == status]
        return documents

    def list_student_documents(
        self, student_id: UUID, status: Optional[ProcessingStatus] = None
    ) -> List[Document]:
        """Returns the student's documents, newest first, optionally filtered by status."""
        documents = self.repository.list_by_student(student_id)
        if status is not None:
            documents = [doc for doc in documents if doc.status == status]
        return documents

    def load_student_document(self, student_id: UUID, document_id: UUID) -> Document:
        """Loads a document only when it belongs to the student."""
        document = self.load_document(document_id)
        if document.student_id != student_id:
            raise DocumentNotFoundError(f"Document with ID {document_id} was not found.")
        return document

    def get_document_content(self, student_id: UUID, document_id: UUID) -> Document:
        """Returns the authorized document including its stored content/reference."""
        return self.load_student_document(student_id, document_id)

    def delete_document(self, document_id: UUID) -> None:
        """Deletes a document and its associated study materials."""
        self.load_document(document_id)
        self.repository.delete(document_id)
        self.study_material_repository.delete_for_document(document_id)

    def process_document(self, document_id: UUID) -> Document:
        """Extracts text pages from a document and updates its processing status."""
        document = self.load_document(document_id)
        document.start_processing()
        self.repository.save(document)
        self.study_material_repository.delete_for_document(document.id)

        try:
            pages = [
                page.strip()
                for page in self.pdf_reader(document.filename, document.content)
            ]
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