import asyncio
from contextlib import asynccontextmanager
from functools import partial
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client

from app.core import metrics
from app.core.config import settings
from app.core.jobs import ArqJobQueue
from app.core.logging import configure_logging
from app.core.redis import create_arq_pool, create_redis_client
from app.core.storage.supabase_storage import SupabasePdfStorageRepository
from app.database.base import check_database_connection
from app.modules.admin.auth import router as auth_router
from app.modules.admin.routes import router as admin_router
from app.modules.documents.routes import router as documents_router
from app.modules.fsrs.routes import router as quiz_router
from app.modules.generation.routes import router as generation_router
from app.modules.materials.routes import router as materials_router
from app.modules.validator.routes import router as validator_router

logger = logging.getLogger(__name__)


async def _queue_reachable(app: FastAPI) -> bool:
    client = getattr(app.state, "redis", None)
    if client is None:
        return False
    try:
        await client.ping()
        return True
    except Exception:
        return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging("api")
    metrics.start_server("api")

    if not check_database_connection():
        raise RuntimeError("Database connection check failed on startup.")

    supabase_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or settings.SUPABASE_KEY.get_secret_value()
    )
    if settings.SUPABASE_URL and supabase_key:
        supabase_client = create_client(settings.SUPABASE_URL, supabase_key)
        bucket_name = (
            os.getenv("SUPABASE_PDF_BUCKET")
            or settings.SUPABASE_BUCKET
        )
        app.state.supabase_storage = SupabasePdfStorageRepository(
            client=supabase_client,
            bucket_name=bucket_name,
        )
    else:
        app.state.supabase_storage = None

    redis_client = create_redis_client(settings.REDIS_URL)
    arq_pool = None
    try:
        await redis_client.ping()
        app.state.redis = redis_client
        arq_pool = await create_arq_pool(settings.REDIS_URL)
        app.state.arq_pool = arq_pool
        app.state.job_queue = ArqJobQueue(arq_pool)
    except Exception as exc:
        logger.warning("Redis/ARQ initialization failed on startup: %s", exc)
        app.state.redis = None
        app.state.arq_pool = None
        app.state.job_queue = None

    probes = [
        asyncio.create_task(metrics.watch(metrics.DATABASE_UP, metrics.database_ok)),
        asyncio.create_task(metrics.watch(metrics.QUEUE_UP, partial(_queue_reachable, app))),
    ]

    try:
        yield
    finally:
        for probe in probes:
            probe.cancel()
        if arq_pool is not None:
            await arq_pool.aclose()
        await redis_client.aclose()


def create_app() -> FastAPI:
    application = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173"),
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(metrics.RequestMetricsMiddleware)

    application.include_router(documents_router)
    application.include_router(generation_router)
    application.include_router(materials_router)
    application.include_router(quiz_router)
    application.include_router(auth_router)
    application.include_router(admin_router)
    application.include_router(validator_router)
    return application


app = create_app()