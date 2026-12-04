from collections.abc import Callable, Iterable
from dataclasses import asdict, is_dataclass
from functools import wraps
import hashlib
import inspect
import json
import logging
from typing import Any, ParamSpec, TypeVar
from uuid import UUID

from redis.asyncio import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)

P = ParamSpec("P")
R = TypeVar("R")

_DEFAULT_REDIS_ATTRS = ("redis", "redis_client")


def _resolve_redis(args: tuple[Any, ...], kwargs: dict[str, Any], redis_attr: str | None) -> Redis | None:
    """Resolve an async Redis client from kwargs, self/args attributes, or default attrs."""
    if "redis" in kwargs and isinstance(kwargs["redis"], Redis):
        return kwargs["redis"]

    candidate = args[0] if args else None
    if candidate is not None:
        attrs = (redis_attr,) if redis_attr else _DEFAULT_REDIS_ATTRS
        for attr in attrs:
            client = getattr(candidate, attr, None)
            if isinstance(client, Redis):
                return client
    return None


def _build_cache_key(
    prefix: str,
    func: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    key_builder: Callable[..., str] | None = None,
) -> str:
    """Build a deterministic Redis cache key."""
    if key_builder is not None:
        return f"{prefix}:{key_builder(*args, **kwargs)}"

    sig = inspect.signature(func)
    bound = sig.bind(*args, **kwargs)
    bound.apply_defaults()

    params = list(sig.parameters.keys())
    if params and params[0] in ("self", "cls"):
        bound.arguments.pop(params[0], None)

    serialized_args = {
        k: v for k, v in bound.arguments.items() if not isinstance(v, Redis)
    }
    payload = json.dumps(serialized_args, sort_keys=True, default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{func.__qualname__}:{digest}"


def _to_json_compatible(obj: Any, seen: set[int] | None = None) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, UUID):
        return str(obj)
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")

    if seen is None:
        seen = set()

    obj_id = id(obj)
    if isinstance(obj, dict):
        if obj_id in seen:
            return "<circular>"
        seen.add(obj_id)
        try:
            return {str(k): _to_json_compatible(v, seen) for k, v in obj.items()}
        finally:
            seen.remove(obj_id)

    if isinstance(obj, (list, tuple)):
        if obj_id in seen:
            return "<circular>"
        seen.add(obj_id)
        try:
            return [_to_json_compatible(item, seen) for item in obj]
        finally:
            seen.remove(obj_id)

    if is_dataclass(obj) and not isinstance(obj, type):
        if obj_id in seen:
            return "<circular>"
        seen.add(obj_id)
        try:
            return {k: _to_json_compatible(v, seen) for k, v in asdict(obj).items()}
        finally:
            seen.remove(obj_id)

    if hasattr(obj, "__dict__"):
        if obj_id in seen:
            return "<circular>"
        seen.add(obj_id)
        try:
            return {
                k: _to_json_compatible(v, seen)
                for k, v in vars(obj).items()
                if not k.startswith("_")
            }
        finally:
            seen.remove(obj_id)

    return str(obj)


def _serialize_value(value: Any) -> str:
    """Serialize a return value into JSON for Redis storage."""
    return json.dumps(_to_json_compatible(value))


def _deserialize_value(raw: str, return_type: Any) -> Any:
    """Deserialize cached JSON back into the expected return type or primitive/dict."""
    data = json.loads(raw)
    if return_type is not None and hasattr(return_type, "model_validate"):
        return return_type.model_validate(data)
    return data


def cached(
    prefix: str,
    ttl: int | None = None,
    key_builder: Callable[..., str] | None = None,
    redis_attr: str | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Cache async function results in Redis; degrades gracefully if Redis is unavailable."""

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        return_type = inspect.signature(func).return_annotation

        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            redis = _resolve_redis(args, kwargs, redis_attr)
            effective_ttl = ttl if ttl is not None else settings.CACHE_DEFAULT_TTL
            key = _build_cache_key(prefix, func, args, kwargs, key_builder=key_builder)

            if redis is not None:
                try:
                    raw = await redis.get(key)
                    if raw is not None:
                        return _deserialize_value(raw, return_type)
                except Exception as exc:
                    logger.warning("Cache read failed for key=%s: %s", key, exc)

            result = await func(*args, **kwargs)

            if redis is not None and result is not None:
                try:
                    await redis.set(key, _serialize_value(result), ex=effective_ttl)
                except Exception as exc:
                    logger.warning("Cache write failed for key=%s: %s", key, exc)

            return result

        return wrapper  # type: ignore[return-value]

    return decorator


def invalidate(
    patterns: str | Iterable[str],
    redis_attr: str | None = None,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Invalidate matching Redis keys after an async operation succeeds."""
    pattern_list = [patterns] if isinstance(patterns, str) else list(patterns)

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            result = await func(*args, **kwargs)
            redis = _resolve_redis(args, kwargs, redis_attr)

            if redis is not None:
                try:
                    for raw_pattern in pattern_list:
                        pattern = raw_pattern.format(*args, **kwargs)
                        keys: list[str] = []
                        async for k in redis.scan_iter(match=pattern):
                            keys.append(k)
                        if keys:
                            await redis.delete(*keys)
                except Exception as exc:
                    logger.warning("Cache invalidation failed for patterns=%s: %s", pattern_list, exc)

            return result

        return wrapper  # type: ignore[return-value]

    return decorator
