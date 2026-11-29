from datetime import datetime, timezone
import hashlib
import io
import logging
from uuid import UUID, uuid4

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.orm import Session

from app.dto.document_dto import DocumentUploadResultDTO
from app.models.documents import Document
from app.models.enums import ProcessingStatus
from app.models.learning import Citation, Flashcard
from app.modules.doc_processing.groq_client import (
    GeneratedStudyMaterial,
    generate_study_material,
)
from app.modules.materials.materials_repository import StudyMaterialRepository
from app.modules.pdf_upload.helpers.constants import (
    MAX_PDF_SIZE_BYTES,
    PDF_MAGIC_HEADER,
)
from app.modules.pdf_upload.helpers.exceptions import (
    FileTooLargeError,
    InvalidPdfError,
    StorageUploadError,
)
from app.modules.pdf_upload.repositories.document_repository import DocumentRepository
from app.modules.pdf_upload.repositories.supabase_storage import ObjectStorageRepository

_CHUNK_SIZE_BYTES = 64 * 1024
_MAX_PROMPT_CHARS = 12_000

logger = logging.getLogger(__name__)


class DocumentUploadService:
    def __init__(
        self,
        *,
        db: Session,
        storage_repo: ObjectStorageRepository,
        document_repo: DocumentRepository,
        materials_repo: StudyMaterialRepository | None = None,
        max_size_bytes: int = MAX_PDF_SIZE_BYTES,
        max_prompt_chars: int = _MAX_PROMPT_CHARS,
    ) -> None:
        self._db = db
        self._storage = storage_repo
        self._documents = document_repo
        self._materials = materials_repo
        self._max_size_bytes = max_size_bytes
        self._max_prompt_chars = max_prompt_chars

    async def upload_pdf(
        self,
        *,
        file: UploadFile,
        title: str,
        student_id: UUID,
        managed_by_validator_id: UUID | None = None,
    ) -> DocumentUploadResultDTO:
        data, sha256, safe_filename, page_count, extracted_text = (
            await self._read_and_validate_pdf(file)
        )
        doc_id = uuid4()
        storage_path = f"students/{student_id}/documents/{doc_id}/{safe_filename}"

        # 1. Încărcare fișier în Supabase Storage
        await self._storage.upload_pdf(
            storage_path=storage_path,
            content=data,
            content_type="application/pdf",
        )

        now = datetime.now(timezone.utc)
        document = Document(
            id=doc_id,
            student_id=student_id,
            managed_by_validator_id=managed_by_validator_id,
            title=title.strip() or safe_filename,
            filename=safe_filename,
            storage_path=storage_path,
            content_type="application/pdf",
            size_bytes=len(data),
            page_count=page_count,
            text=extracted_text,
            sha256=sha256,
            status=ProcessingStatus.UPLOADED,
            uploaded_at=now,
        )

        # 2. Persistență în BD (cu rollback pe Storage dacă eșuează)
        try:
            saved = self._documents.create(document)
            self._documents.commit()
        except Exception:
            try:
                await self._storage.delete_pdf(storage_path=storage_path)
            except Exception:
                pass
            raise

        # 3. Generare automată summary + flashcards (dacă există text și materials_repo)
        if extracted_text and self._materials is not None:
            try:
                prompt_text = extracted_text[: self._max_prompt_chars]
                generated: GeneratedStudyMaterial = generate_study_material(prompt_text)

                summary_citation = Citation(
                    id=uuid4(),
                    page_number=generated.summary_citation.page_number,
                    source_excerpt=generated.summary_citation.source_excerpt,
                )
                flashcards = [
                    Flashcard(
                        id=uuid4(),
                        document_id=saved.id,
                        question=card.question,
                        answer=card.answer,
                        citations=[
                            Citation(
                                id=uuid4(),
                                page_number=c.page_number,
                                source_excerpt=c.source_excerpt,
                            )
                            for c in card.citations
                        ],
                    )
                    for card in generated.flashcards
                ]

                self._materials.save_study_material(
                    saved.id,
                    generated.summary,
                    summary_citation,
                    flashcards,
                )
                saved.status = ProcessingStatus.COMPLETED
                self._documents.commit()
            except Exception:
                logger.exception(
                    "Automatic study material generation failed for document %s",
                    saved.id,
                )
                try:
                    self._db.rollback()
                    saved.status = ProcessingStatus.FAILED
                    self._documents.commit()
                except Exception:
                    pass

        # 4. Generare signed URL (opțional, nu blochează upload-ul dacă pică)
        try:
            download_url = await self._storage.create_signed_download_url(
                storage_path=saved.storage_path,
                expires_in_seconds=3600,
            )
        except StorageUploadError:
            download_url = None

        return DocumentUploadResultDTO(
            document_id=saved.id,
            student_id=saved.student_id,
            title=saved.title,
            filename=saved.filename,
            storage_path=saved.storage_path,
            size_bytes=saved.size_bytes,
            page_count=saved.page_count,
            text=saved.text,
            sha256=saved.sha256,
            status=saved.status.value,
            uploaded_at=saved.uploaded_at,
            download_url=download_url,
        )

    async def _read_and_validate_pdf(
        self, file: UploadFile
    ) -> tuple[bytes, str, str, int, str | None]:
        hasher = hashlib.sha256()
        chunks: list[bytes] = []
        total_bytes = 0

        try:
            while True:
                chunk = await file.read(_CHUNK_SIZE_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > self._max_size_bytes:
                    raise FileTooLargeError(
                        f"PDF exceeds maximum size of {self._max_size_bytes} bytes"
                    )
                hasher.update(chunk)
                chunks.append(chunk)
        finally:
            await file.close()

        data = b"".join(chunks)
        if not data or not data.startswith(PDF_MAGIC_HEADER):
            raise InvalidPdfError("Uploaded file does not have a valid %PDF- header")

        try:
            reader = PdfReader(io.BytesIO(data))
            page_count = len(reader.pages)
            pages_text: list[str] = []
            for idx, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").replace("\x00", "").strip()
                if page_text:
                    pages_text.append(f"--- Page {idx} ---\n{page_text}")
            extracted_text = "\n\n".join(pages_text) if pages_text else None
        except PdfReadError as exc:
            raise InvalidPdfError("Uploaded file is not a valid readable PDF") from exc

        if page_count <= 0:
            raise InvalidPdfError("Uploaded PDF has no pages")

        safe_filename = (file.filename or "document.pdf").split("/")[-1].split("\\")[-1]
        return data, hasher.hexdigest(), safe_filename, page_count, extracted_text
