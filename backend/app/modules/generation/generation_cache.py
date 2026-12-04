import hashlib
import json
import logging
from typing import Any

from redis.asyncio import Redis

from app.core.config import settings
from app.modules.generation.llm_client import GeneratedStudyMaterial

logger = logging.getLogger(__name__)


class GenerationCache:
    """Redis cache for generated study materials keyed by content, pages, and prompt version."""

    def __init__(
        self,
        redis: Redis | None = None,
        ttl_seconds: int | None = None,
        key_prefix: str = "gen_material",
    ) -> None:
        self._redis = redis
        self._ttl_seconds = (
            ttl_seconds if ttl_seconds is not None else settings.CACHE_GENERATION_TTL
        )
        self._key_prefix = key_prefix

    @staticmethod
    def compute_content_sha256(content: str | bytes) -> str:
        """Compute a SHA-256 hex digest for source text or raw bytes."""
        data = content.encode("utf-8") if isinstance(content, str) else content
        return hashlib.sha256(data).hexdigest()

    def build_key(
        self,
        content_sha256: str,
        start_page: int,
        end_page: int,
        prompt_version: str,
        model_name: str | None = None,
    ) -> str:
        """Build a deterministic cache key from content hash, page range, and prompt version."""
        resolved_model = model_name or settings.GROQ_MODEL
        raw_payload = json.dumps(
            {
                "sha256": content_sha256,
                "start_page": start_page,
                "end_page": end_page,
                "prompt_version": prompt_version,
                "model": resolved_model,
            },
            sort_keys=True,
        )
        digest = hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()[:24]
        return f"{self._key_prefix}:{prompt_version}:{start_page}-{end_page}:{digest}"

    async def get(
        self,
        *,
        content_sha256: str,
        start_page: int,
        end_page: int,
        prompt_version: str,
        model_name: str | None = None,
    ) -> GeneratedStudyMaterial | None:
        """Retrieve cached study material if present, or None on miss or Redis error."""
        if self._redis is None:
            return None

        key = self.build_key(
            content_sha256=content_sha256,
            start_page=start_page,
            end_page=end_page,
            prompt_version=prompt_version,
            model_name=model_name,
        )
        try:
            raw = await self._redis.get(key)
            if raw is None:
                return None
            payload: str | dict[str, Any] = (
                raw if isinstance(raw, str) else json.dumps(raw)
            )
            if isinstance(payload, dict):
                return GeneratedStudyMaterial.model_validate(payload)
            return GeneratedStudyMaterial.model_validate_json(payload)
        except Exception as exc:
            logger.warning("Generation cache read failed for key=%s: %s", key, exc)
            return None

    async def set(
        self,
        *,
        content_sha256: str,
        start_page: int,
        end_page: int,
        prompt_version: str,
        material: GeneratedStudyMaterial,
        model_name: str | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store generated study material in Redis with TTL."""
        if self._redis is None:
            return

        key = self.build_key(
            content_sha256=content_sha256,
            start_page=start_page,
            end_page=end_page,
            prompt_version=prompt_version,
            model_name=model_name,
        )
        effective_ttl = (
            ttl_seconds if ttl_seconds is not None else self._ttl_seconds
        )
        try:
            serialized = material.model_dump_json()
            await self._redis.set(key, serialized, ex=effective_ttl)
        except Exception as exc:
            logger.warning("Generation cache write failed for key=%s: %s", key, exc)

    async def invalidate(
        self,
        *,
        content_sha256: str,
        start_page: int,
        end_page: int,
        prompt_version: str,
        model_name: str | None = None,
    ) -> None:
        """Delete a specific cached generation entry if present."""
        if self._redis is None:
            return

        key = self.build_key(
            content_sha256=content_sha256,
            start_page=start_page,
            end_page=end_page,
            prompt_version=prompt_version,
            model_name=model_name,
        )
        try:
            await self._redis.delete(key)
        except Exception as exc:
            logger.warning("Generation cache delete failed for key=%s: %s", key, exc)