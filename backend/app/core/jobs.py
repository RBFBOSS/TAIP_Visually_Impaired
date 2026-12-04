from datetime import timedelta
from typing import Any, Protocol
from arq.connections import ArqRedis


class JobQueue(Protocol):
    """Generic async job queue interface with no domain logic."""

    async def enqueue(
        self,
        job_name: str,
        *args: Any,
        job_id: str | None = None,
        defer_by: timedelta | float | int | None = None,
        **kwargs: Any,
    ) -> str | None:
        """Enqueue a job by function name and return the job ID if available."""
        ...


class ArqJobQueue:
    """ARQ-backed implementation of JobQueue."""

    def __init__(self, pool: ArqRedis) -> None:
        self._pool = pool

    async def enqueue(
        self,
        job_name: str,
        *args: Any,
        job_id: str | None = None,
        defer_by: timedelta | float | int | None = None,
        **kwargs: Any,
    ) -> str | None:
        job = await self._pool.enqueue_job(
            job_name,
            *args,
            _job_id=job_id,
            _defer_by=defer_by,
            **kwargs,
        )
        return job.job_id if job is not None else None