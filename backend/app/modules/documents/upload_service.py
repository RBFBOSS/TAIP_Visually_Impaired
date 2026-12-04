from datetime import datetime, timezone
import hashlib
import io
import logging
from uuid import UUID, uuid4

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.jobs import JobQueue
from app.core.storage.object_storage import ObjectStorageRepository
from app.dto.document_dto import DocumentUploadResultDTO
from app.models.documents import Document
from app.models.enums import ProcessingStatus
from app.modules.documents.document_repository import DocumentRepository
from app.modules.documents.constants import (
    MAX_PDF_SIZE_BYTES,
    PDF_MAGIC_HEADER,
    CHUNK_SIZE_BYTES
)
from app.modules.documents.exceptions import (
    FileTooLargeError,
    InvalidPdfError,
    StorageUploadError,
)


logger = logging.getLogger(__name__)


class DocumentUploadService:
    """Validates, stores, persists metadata, and enqueues generation jobs."""

    def __init__(
        self,
        *,
        storage_repo: ObjectStorageRepository,
        document_repo: DocumentRepository,
        job_queue: JobQueue | None = None,
        max_size_bytes: int = MAX_PDF_SIZE_BYTES,
    ) -> None:
        self._storage = storage_repo
        self._documents = document_repo
        self._job_queue = job_queue
        self._max_size_bytes = max_size_bytes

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

        await self._storage.upload_pdf(
            storage_path=storage_path,
            content=data,
            content_type="application/pdf",
        )

        initial_status = (
            ProcessingStatus.QUEUED
            if extracted_text and self._job_queue is not None
            else ProcessingStatus.UPLOADED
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
            status=initial_status,
            uploaded_at=now,
        )

        try:
            saved = self._documents.create(document)
            self._documents.commit()
        except Exception:
            try:
                await self._storage.delete_pdf(storage_path=storage_path)
            except Exception:
                pass
            raise

        if extracted_text and self._job_queue is not None:
            try:
                await self._job_queue.enqueue(
                    "generate_study_material_task",
                    str(saved.id),
                    str(student_id),
                    job_id=f"gen:{saved.id}",
                )
            except Exception:
                logger.exception(
                    "Failed to enqueue generation job for document %s",
                    saved.id,
                )
                saved.status = ProcessingStatus.FAILED
                self._documents.commit()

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
                chunk = await file.read(CHUNK_SIZE_BYTES)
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