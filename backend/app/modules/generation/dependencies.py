from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.modules.documents.document_repository import (
    DocumentRepository,
    SqlAlchemyDocumentRepository,
)
from app.modules.documents.document_service import DocumentService
from app.modules.generation.generation_cache import GenerationCache
from app.modules.generation.generation_service import GenerationService
from app.modules.generation.groq_client import GroqStudyMaterialClient
from app.modules.generation.llm_client import StudyMaterialGenerator
from app.modules.materials.materials_repository import StudyMaterialRepository


def get_document_repository(db: Session = Depends(get_db)) -> DocumentRepository:
    """One database session per request."""
    return SqlAlchemyDocumentRepository(db)


def get_materials_repository(db: Session = Depends(get_db)) -> StudyMaterialRepository:
    """One database session per request."""
    return StudyMaterialRepository(db)


def get_document_service(
    repository: DocumentRepository = Depends(get_document_repository),
    study_material_repository: StudyMaterialRepository = Depends(get_materials_repository),
) -> DocumentService:
    return DocumentService(
        repository=repository,
        study_material_repository=study_material_repository,
    )


def get_llm_client() -> StudyMaterialGenerator:
    return GroqStudyMaterialClient()


def get_redis_client(request: Request) -> Redis | None:
    return getattr(request.app.state, "redis", None)


def get_generation_cache(
    redis: Redis | None = Depends(get_redis_client),
) -> GenerationCache:
    return GenerationCache(
        redis=redis,
        ttl_seconds=settings.CACHE_GENERATION_TTL,
    )


def get_generation_service(
    document_repository: DocumentRepository = Depends(get_document_repository),
    study_material_repository: StudyMaterialRepository = Depends(get_materials_repository),
    llm_client: StudyMaterialGenerator = Depends(get_llm_client),
    cache: GenerationCache = Depends(get_generation_cache),
) -> GenerationService:
    return GenerationService(
        document_repository=document_repository,
        study_material_repository=study_material_repository,
        llm_client=llm_client,
        cache=cache,
    )


def build_generation_service(
    session: Session,
    redis: Redis | None = None,
) -> GenerationService:
    document_repository = SqlAlchemyDocumentRepository(session)
    study_material_repository = StudyMaterialRepository(session)
    llm_client = GroqStudyMaterialClient()
    cache = GenerationCache(
        redis=redis,
        ttl_seconds=settings.CACHE_GENERATION_TTL,
    )
    return GenerationService(
        document_repository=document_repository,
        study_material_repository=study_material_repository,
        llm_client=llm_client,
        cache=cache,
    )