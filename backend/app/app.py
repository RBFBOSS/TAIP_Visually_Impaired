from contextlib import asynccontextmanager
import os

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client

from app.modules.admin.auth import router as auth_router
from app.modules.admin.routes import router as admin_router
from app.database.base import check_database_connection
from app.modules.fsrs.routes import router as quiz_router
from app.modules.pdf_upload.routes import router as pdf_upload_router
from app.modules.doc_processing.routes import router as doc_processing_router
from app.modules.materials.routes import router as materials_router
from app.modules.pdf_upload.repositories.supabase_storage import SupabasePdfStorageRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not check_database_connection():
        raise RuntimeError("Database connection check failed on startup.")

    if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
                supabase_client = create_client(
                        os.environ["SUPABASE_URL"],
                        os.environ["SUPABASE_SERVICE_ROLE_KEY"],
                )
                app.state.supabase_storage = SupabasePdfStorageRepository(
                client = supabase_client,
                bucket_name = os.environ.get("SUPABASE_PDF_BUCKET", "pdf_files"),
                )
    else:
        app.state.supabase_storage = None
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173"),
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(pdf_upload_router)
app.include_router(doc_processing_router)
app.include_router(materials_router)
app.include_router(quiz_router)
app.include_router(auth_router)
app.include_router(admin_router)