from fastapi import Depends
from sqlalchemy.orm import Session

from .pdf_reader import read_pdf
from .groq_client import generate_study_material
from app.database.session import get_db
from .document_service import DocumentService
from app.modules.materials.materials_repository import StudyMaterialRepository
from app.modules.pdf_upload.repositories.document_repository import DocumentRepository
from app.modules.materials.materials_service import MaterialsService


def get_decuments_repository(db: Session = Depends(get_db)) -> DocumentRepository:
    """One database session per request."""
    return DocumentRepository(db)


def get_materials_repository(db: Session = Depends(get_db)) -> StudyMaterialRepository:
    """One database session per request."""
    return StudyMaterialRepository(db)


def get_document_service(
    repository: DocumentRepository = Depends(get_decuments_repository),
    study_material_repository: StudyMaterialRepository = Depends(get_materials_repository),
) -> DocumentService:
    return DocumentService(
        repository=repository,
        studyMaterialRepository=study_material_repository,
        pdf_reader=read_pdf,
        study_material_generator=generate_study_material,
    )


def get_materials_service(
    repository: StudyMaterialRepository = Depends(get_materials_repository),
) -> MaterialsService:
    return MaterialsService(
        repository=repository
    )