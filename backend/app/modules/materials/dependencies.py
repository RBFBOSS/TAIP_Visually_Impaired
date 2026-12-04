from dataclasses import asdict, is_dataclass

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.materials.materials_repository import StudyMaterialRepository
from app.modules.materials.materials_service import MaterialsService


def _citation_to_dict(citation) -> dict | None:
    if citation is None:
        return None
    if hasattr(citation, "model_dump"):
        data = citation.model_dump()
    elif is_dataclass(citation):
        data = asdict(citation)
    else:
        data = {
            "id": getattr(citation, "id", None),
            "page_number": getattr(citation, "page_number", None),
            "source_excerpt": getattr(citation, "source_excerpt", None),
        }

    if (
        data.get("id") is None
        or data.get("page_number") is None
        or data.get("source_excerpt") is None
    ):
        return None

    return {
        "id": data["id"],
        "page_number": data["page_number"],
        "source_excerpt": data["source_excerpt"],
    }


def get_materials_repository(db: Session = Depends(get_db)) -> StudyMaterialRepository:
    """Create a StudyMaterialRepository bound to the current request session."""
    return StudyMaterialRepository(db=db)


def get_redis_client(request: Request) -> Redis | None:
    """Retrieve the Redis client initialized during app lifespan startup, if available."""
    return getattr(request.app.state, "redis", None)


def get_materials_service(
    repository: StudyMaterialRepository = Depends(get_materials_repository),
    redis: Redis | None = Depends(get_redis_client),
) -> MaterialsService:
    """Build MaterialsService per request with optional Redis caching."""
    return MaterialsService(
        repository=repository,
        redis=redis,
    )