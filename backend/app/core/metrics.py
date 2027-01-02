"""Prometheus metrics for the API and the background worker.

The metrics are served on ``METRICS_PORT`` (unset by default) by a separate
internal HTTP server, never by the API itself, so they cannot be reached
through the public reverse proxy. All collectors are created at import time and
therefore registered once per process, however many times the app is built.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from arq.constants import default_queue_name
from prometheus_client import REGISTRY, Counter, Gauge, Histogram, Summary, start_http_server
from sqlalchemy import text

from app.core.config import settings
from app.database.connection import engine

logger = logging.getLogger(__name__)

HTTP_REQUESTS = Counter(
    "api_http_requests_total",
    "HTTP requests handled by the API.",
    ("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "api_http_request_duration_seconds",
    "Time spent handling HTTP requests.",
    ("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
DATABASE_UP = Gauge("api_database_up", "1 when the database answers a test query, else 0.")
QUEUE_UP = Gauge("api_job_queue_up", "1 when the job queue (Redis) is reachable, else 0.")

GENERATION_JOBS = Counter(
    "generation_jobs_total",
    "Study-material generation jobs by outcome.",
    ("outcome",),
)
GENERATION_DURATION = Summary(
    "generation_job_duration_seconds",
    "Time spent on study-material generation jobs.",
)
QUEUE_SIZE = Gauge("worker_queue_size", "Jobs waiting for or being run by the worker.")
WORKER_DATABASE_UP = Gauge("worker_database_up", "1 when the database answers a test query, else 0.")

_server_started = False

# Gauges that only one of the two processes measures. The other process does
# not export them at all, so that a value is never missing where it is expected
# and never a stale 0 somewhere else.
GAUGES_OF = {
    "api": (DATABASE_UP, QUEUE_UP),
    "worker": (QUEUE_SIZE, WORKER_DATABASE_UP),
}


def start_server(service: str) -> None:
    """Serve the metrics of ``service`` ("api" or "worker") on ``METRICS_PORT``.

    Does nothing when the port is unset."""
    global _server_started
    if _server_started or not settings.METRICS_PORT:
        return
    for owner, gauges in GAUGES_OF.items():
        if owner != service:
            for gauge in gauges:
                try:
                    REGISTRY.unregister(gauge)
                except KeyError:
                    pass  # already removed in this process
    start_http_server(settings.METRICS_PORT, addr="0.0.0.0")
    _server_started = True


def record_request(
    method: str,
    route: str,
    status: int,
    duration: float,
) -> None:
    """Count one finished HTTP request and record how long it took."""
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_DURATION.labels(method, route).observe(duration)


def record_generation_job(outcome: str, duration: float) -> None:
    """Count one finished generation job (``success`` or ``failure``) and its time."""
    GENERATION_JOBS.labels(outcome).inc()
    GENERATION_DURATION.observe(duration)


async def database_ok() -> bool:
    """True when the database answers ``SELECT 1``."""
    def query() -> bool:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    try:
        return await asyncio.to_thread(query)
    except Exception:
        return False


async def queue_size(redis: Any) -> int:
    """Number of jobs waiting for the worker or being run by it.

    ``redis`` is the async client the worker already uses, so the call is
    awaited directly.
    """
    return int(await redis.zcard(default_queue_name))


async def watch(gauge: Gauge, probe: Callable[[], Awaitable[int | bool]], interval: float = 30.0) -> None:
    """Keep ``gauge`` up to date by running ``probe`` every ``interval`` seconds.

    A probe that raises sets the gauge to 0, which is the value monitoring
    alerts on.
    """
    while True:
        try:
            gauge.set(int(await probe()))
        except Exception as exc:
            gauge.set(0)
            logger.warning("Health probe failed: %s", exc)
        await asyncio.sleep(interval)


class RequestMetricsMiddleware:
    """Pure ASGI middleware that counts requests by route template and status.

    Requests that match no route are reported under ``unmatched`` so that
    internet scanners cannot create a new series per random URL.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status = 500

        async def send_wrapper(message: dict[str, Any]) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Starlette stores the matched route in the scope; 500 stays when the
            # exception escaped the app.
            route = scope.get("route")
            record_request(
                scope["method"],
                getattr(route, "path", "unmatched"),
                status,
                time.perf_counter() - start,
            )
