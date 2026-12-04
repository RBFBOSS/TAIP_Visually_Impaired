from arq.connections import RedisSettings, create_pool
from redis.asyncio import Redis, from_url

from app.core.config import settings


def get_redis_settings(redis_url: str | None = None) -> RedisSettings:
    """Build ARQ RedisSettings from a Redis URL."""
    url = redis_url or settings.REDIS_URL
    return RedisSettings.from_dsn(url)


def create_redis_client(redis_url: str | None = None) -> Redis:
    """Create an async Redis client for caching and general operations."""
    url = redis_url or settings.REDIS_URL
    return from_url(url, encoding="utf-8", decode_responses=True)


async def create_arq_pool(redis_url: str | None = None):
    """Create an ARQ connection pool for enqueueing background jobs."""
    return await create_pool(get_redis_settings(redis_url))