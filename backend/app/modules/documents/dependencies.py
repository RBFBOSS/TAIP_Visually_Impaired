from fastapi import Depends, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.jobs import JobQueue
from app.core.storage.object_storage import ObjectStorageRepository
from app.database.session import get_db
from app.modules.admin.auth import CurrentUser, get_current_user
from app.modules.documents.document_repository import (
    DocumentRepository,
    SqlAlchemyDocumentRepository,
)
from app.modules.documents.document_service import DocumentService
from app.modules.documents.constants import (
    ALLOWED_PDF_CONTENT_TYPES,
    MAX_PDF_SIZE_BYTES,
)
from app.modules.documents.upload_service import DocumentUploadService
from app.modules.materials.materials_repository import StudyMaterialRepository


def require_instructor_or_admin(
    user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    if user.role not in ("validator", "admin"):
        raise HTTPException(403, "Validator or administrator access required")
    return user


def get_storage_client(request: Request) -> ObjectStorageRepository:
    """Retrieve the storage client initialized during app lifespan startup."""
    storage = getattr(request.app.state, "supabase_storage", None)
    if storage is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Storage client is not initialized",
        )
    return storage


def get_job_queue(request: Request) -> JobQueue | None:
    """Retrieve the job queue initialized during app lifespan startup, if available."""
    return getattr(request.app.state, "job_queue", None)


def get_document_repository(db: Session = Depends(get_db)) -> DocumentRepository:
    """Create a DocumentRepository bound to the current request session."""
    return SqlAlchemyDocumentRepository(db=db)


def get_materials_repository(db: Session = Depends(get_db)) -> StudyMaterialRepository:
    """Create a StudyMaterialRepository bound to the current request session."""
    return StudyMaterialRepository(db=db)


def get_document_service(
    request: Request,
    repository: DocumentRepository = Depends(get_document_repository),
    study_material_repository: StudyMaterialRepository = Depends(get_materials_repository),
) -> DocumentService:
    """Build DocumentService per request."""
    storage_repo = getattr(request.app.state, "supabase_storage", None)
    # If ObjectStorageRepository wraps the Supabase client (e.g., storage_repo.client),
    # pass the underlying client; otherwise pass storage_repo directly:
    raw_client = getattr(storage_repo, "client", storage_repo)
    return DocumentService(
        repository=repository,
        study_material_repository=study_material_repository,
        storage_client=raw_client,
    )


def get_upload_service(
    request: Request,
    db: Session = Depends(get_db),
) -> DocumentUploadService:
    """Build DocumentUploadService per request with a fresh SQLAlchemy Session."""
    storage = get_storage_client(request)
    repository = SqlAlchemyDocumentRepository(db=db)
    job_queue = get_job_queue(request)
    return DocumentUploadService(
        storage_repo=storage,
        document_repo=repository,
        job_queue=job_queue,
    )


async def validate_pdf_upload(file: UploadFile) -> UploadFile:
    """Early HTTP-level check for filename, content type, and declared/streamed size."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf files are accepted",
        )

    if file.content_type and file.content_type.lower() not in ALLOWED_PDF_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported content type: {file.content_type}",
        )

    if file.size is not None and file.size > MAX_PDF_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF exceeds maximum allowed size of {MAX_PDF_SIZE_BYTES} bytes",
        )

    return file