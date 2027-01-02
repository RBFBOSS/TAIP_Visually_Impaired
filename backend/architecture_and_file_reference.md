# Platform Architecture & File Reference

This document explains how the educational platform operates end-to-end—covering PDF ingestion, background AI study-material generation via ARQ and Redis, caching, and Docker orchestration—along with the exact role of every generated and refactored file.

---

## 1. High-Level System Architecture

The application decouples fast HTTP user interactions from slow LLM (Groq) processing by introducing **Redis** (as both a message broker and read-through cache) and an **ARQ background worker** alongside **FastAPI**, **PostgreSQL/Supabase**, and the **React/Vite** frontend.

```text
+-------------------+       HTTP / REST       +------------------------+
|  React + Vite     | ----------------------> |  FastAPI (`api`)       |
|  Frontend (:5173) | <---------------------- |  Backend (:8000)       |
+-------------------+                         +------------------------+
                                                 |          |         |
                         1. Upload PDF           |          |         | 3. Read/Write
                         v                       |          |         |    Materials
               +-------------------+             |          |         v
               | Supabase Storage  |             |          |  +---------------+
               | (PDF Binaries)    |             |          |  |  PostgreSQL   |
               +-------------------+             |          |  |  (Metadata &  |
                                                 |          |  |  Flashcards)  |
                         2. Enqueue Job          |          |  +---------------+
                         v                       |          |         ^
               +-------------------+ <-----------+          |         |
               |   Redis (:6379)   | <----------------------+         |
               |  Queue + Cache    |   4. Check / Populate Cache      |
               +-------------------+                                  |
                         |                                            |
                         | 5. Dequeue Task                            | 6. Persist
                         v                                            |    Results
               +------------------------+                             |
               |  ARQ Worker (`worker`) | ----------------------------+
               |  Groq LLM Generation   |
               +------------------------+
```

---

## 2. End-to-End Execution Flows

### Flow A: PDF Upload & Automatic Queuing
1. **HTTP Validation (`POST /documents/upload`):** `documents/routes.py` receives the multipart PDF upload and validates file extension, MIME type, and maximum size via `validate_pdf_upload`.
2. **Binary & Text Processing:** `DocumentUploadService` streams the file, computes its `SHA-256` hash, verifies the `%PDF-` header, and extracts per-page text (`--- Page N ---`) using `pypdf`.
3. **Cloud Storage & Database Persistence:** The raw PDF bytes are uploaded to Supabase Storage (`SupabasePdfStorageRepository`), and document metadata is saved to PostgreSQL with initial status `QUEUED` (or `UPLOADED` if no queue/text is available). If database persistence fails, the uploaded file is rolled back from Supabase Storage.
4. **Job Enqueue:** `DocumentUploadService` enqueues `generate_study_material_task` into Redis via `ArqJobQueue` (`job_id="gen:<document_id>"`) and immediately returns `201 Created` with a signed download URL—without waiting for the LLM.

### Flow B: On-Demand Page-Range Generation
1. **Request (`POST /documents/{document_id}/generate`):** `generation/routes.py` verifies document ownership and validates the requested `fromPage`, `toPage`, and `forceRegenerate` query parameters.
2. **Enqueue & Immediate Response:** It pushes `generate_study_material_task` onto the ARQ queue with a deterministic `job_id` (`gen:<doc_id>:<start>:<end>`) and returns `202 Accepted`.

### Flow C: Background Worker & LLM Generation
1. **Task Execution:** The standalone `worker` container (`arq app.worker.WorkerSettings`) picks up `generate_study_material_task` from Redis.
2. **Session & Service Wiring:** `tasks.py` opens a synchronous SQLAlchemy session from `SessionLocal`, constructs `GenerationService` via `build_generation_service(session)`, and runs generation inside `asyncio.to_thread(...)`.
3. **Generation Cache Check:** `GenerationService` computes a deterministic cache key from the document's `SHA-256`, page range, `PROMPT_VERSION`, and model name:
   - **Cache Hit (unless `force_regenerate=True`):** Returns the cached `GeneratedStudyMaterial` directly from Redis without calling Groq.
   - **Cache Miss:** Calls `GroqStudyMaterialClient.generate_study_material()`, enforcing a strict JSON schema (`GeneratedStudyMaterial`) tailored for screen-reader accessibility, then stores the result in Redis with TTL.
4. **Persistence & Status Update:** Summaries, page-level citations, and flashcards are saved to PostgreSQL (`StudyMaterialRepository`), and the document status is updated to `COMPLETED` (or `FAILED` with an `error_message` on exception).

### Flow D: Reading Study Materials (Cached)
1. **Client Polling & Fetch:** The frontend polls `GET /documents/{document_id}/status` until `status == "COMPLETED"`, then requests summaries or flashcards through `MaterialsService`.
2. **Read-Through Cache & Invalidation:** `MaterialsService` uses `@cached` decorators to serve summaries and flashcards from Redis (`materials:doc:{id}:summary`, `materials:doc:{id}:flashcards`) and `@invalidate` decorators to clear stale entries whenever materials are regenerated or deleted.

---

## 3. File-by-File Reference

### Infrastructure & Docker Orchestration
* **`docker-compose.yml` (Project Root):** Orchestrates all four services (`redis`, `api`, `worker`, and `frontend`) on a shared Docker network, wires environment variables from `./backend/.env`, mounts source volumes for hot-reloading, and enforces Redis healthchecks before starting `api` and `worker`.
* **`backend/Dockerfile`:** Builds the Python 3.11 slim image shared by both the FastAPI server (`api`) and the background worker (`worker`), installing system dependencies and Python packages from `requirements.txt`.
* **`frontend/Dockerfile`:** Builds the Node 20 Alpine image for the React/TypeScript/Vite frontend and exposes port `5173`.

### Core & Worker Entrypoints
* **`backend/app/app.py`:** Defines the FastAPI application factory (`create_app`) and `lifespan` startup/shutdown hook. Initializes and verifies the database connection, configures Supabase Storage (`app.state.supabase_storage`), connects the async Redis client and ARQ job queue (`app.state.job_queue`), configures CORS, and registers all module routers.
* **`backend/app/worker.py`:** Defines `WorkerSettings` and startup/shutdown lifecycle hooks for the ARQ worker process (`arq app.worker.WorkerSettings`), injecting `SessionLocal` into the worker context.
* **`backend/app/core/logging.py`:** Configures logging for the API and the worker: one JSON object per line outside development, `LOG_LEVEL` honoured, uvicorn and arq routed to the same handler, access lines without the visitor's address or query string, e-mail addresses masked, and every line counted in the `app_log_records_total` metric.
* **`backend/app/core/metrics.py`:** Defines the Prometheus metrics (requests by route pattern and status, database and job-queue health, generation job outcomes, worker queue size) and serves them on an internal port (`METRICS_PORT`) that only Prometheus can reach. See `observability/README.md` at the repository root for the monitoring stack (`docker-compose.vps.yml`, `docker-compose.observability.yml`, `Caddyfile.vps`).
* **`backend/app/core/storage/object_storage.py`:** Defines the abstract base class `ObjectStorageRepository` specifying the binary storage contract (`upload_pdf`, `download_pdf`, `delete_pdf`, `create_signed_download_url`), decoupling services from Supabase-specific SDK details.

### Documents Module (`backend/app/modules/documents/`)
* **`upload_service.py` (`DocumentUploadService`):** Handles streaming PDF validation, `SHA-256` hashing, `pypdf` text extraction, Supabase upload with rollback safety, PostgreSQL metadata persistence, and asynchronous ARQ job enqueuing.
* **`routes.py`:** Exposes REST endpoints under `/documents` for uploading PDFs (`POST /upload`), listing documents (`GET /`), fetching document details (`GET /{document_id}`), polling processing status (`GET /{document_id}/status`), and deleting documents (`DELETE /{document_id}`).
* **`dependencies.py`:** Provides FastAPI dependency injectors for `DocumentRepository`, `DocumentService`, `DocumentUploadService`, `ObjectStorageRepository`, `JobQueue`, and upload validation.
* **`schemas.py`:** Defines Pydantic request/response contracts (`DocumentUploadResponse`, `DocumentSummaryResponse`, `DocumentDetailResponse`, `DocumentStatusResponse`).

### Generation Module (`backend/app/modules/generation/`)
* **`llm_client.py`:** Defines the `StudyMaterialGenerator` protocol and strict Pydantic structured-output schemas (`Citation`, `GeneratedFlashcard`, `GeneratedStudyMaterial`) shared across LLM providers and caches.
* **`prompts.py`:** Centralizes the screen-reader-friendly system prompt (`STUDY_MATERIAL_SYSTEM_PROMPT`) and user prompt builder (`build_study_material_user_prompt`).
* **`groq_client.py` (`GroqStudyMaterialClient`):** Implements `StudyMaterialGenerator` using the Groq SDK with strict JSON schema response formatting (`json_schema`) and configurable model, timeout, and reasoning effort.
* **`generation_cache.py` (`GenerationCache`):** Manages Redis caching for LLM outputs keyed by content `SHA-256`, page range (`start_page`-`end_page`), `PROMPT_VERSION`, and model name, gracefully degrading on Redis errors.
* **`generation_service.py` (`GenerationService`):** Coordinates page selection, character-limit checks, cache lookups/writes, LLM invocation, status/error tracking, and database persistence of generated summaries and flashcards.
* **`tasks.py`:** Implements the ARQ job function (`generate_study_material_task`) that bridges async worker execution with synchronous SQLAlchemy sessions via `asyncio.to_thread`.
* **`routes.py`:** Exposes `POST /documents/{document_id}/generate` (`202 Accepted`) to validate page bounds and enqueue background generation jobs.
* **`dependencies.py`:** Provides both FastAPI request-scoped dependency injectors (`get_generation_service`) and a standalone factory (`build_generation_service`) for background workers.
* **`schemas.py`:** Defines `GenerationEnqueueRequest` and `GenerationEnqueueResponse`.
* **`helpers/constants.py`:** Defines `PROMPT_VERSION` (used for cache busting when prompts change), `DEFAULT_PAGE_SPAN`, and `MAX_SOURCE_CHARS`.

### Materials Module (`backend/app/modules/materials/`)
* **`materials_service.py` (`MaterialsService`):** Provides async read/write operations for persisted summaries and flashcards wrapped with `@cached` and `@invalidate` Redis decorators.
* **`dependencies.py`:** Supplies FastAPI dependency injectors (`get_materials_repository`, `get_redis_client`, `get_materials_service`) wiring Redis caching into `MaterialsService`.