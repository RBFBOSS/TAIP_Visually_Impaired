# AI Assistance Report

AI assistance was used as a collaborative development and debugging partner while building and integrating the PDF upload module for the educational platform tailored to visually impaired users.

### 1. Backend Architecture & Implementation (FastAPI)
- **Modular Structure:** Helped design and organize the backend layers (`api/`, `domain/`, `repositories/`, and `services/`) for clean separation of concerns.
- **Supabase Integration:** Assisted in implementing the storage repository (`SupabasePdfStorageRepository`) and metadata repository to handle PDF uploads, validation, and retrieval via Supabase Storage.
- **Application Lifecycle & Middleware:** Guided the setup of FastAPI's `lifespan` context manager, CORS configuration, and environment variable loading (`python-dotenv`).

### 2. Frontend Accessibility & Integration (React / TypeScript)
- **Accessible UI (`DocumentsPage.tsx`):** Provided guidance on implementing accessible file upload controls, ARIA attributes, live regions for status updates, error announcements, and keyboard focus management for visually impaired users.
- **API Communication:** Assisted in structuring multipart `FormData` requests and aligning frontend endpoints with backend routes.

### 3. Configuration & Troubleshooting
- **Environment & API Keys:** Clarified the distinction between Supabase URLs, publishable keys, and secret service role keys for server-side `.env` configuration.
- **Debugging & Diagnostics:** Helped diagnose and resolve runtime issues step-by-step, including:
  - Relative vs. absolute API paths (`404 Not Found`) and server startup (`ERR_CONNECTION_REFUSED`).
  - Python module import paths (`app.pdf_upload.*`) and Uvicorn entry points (`app.app:app`).
  - Route prefix alignment and FastAPI `422 Unprocessable Content` validation errors.

Gemini chat URL: https://gemini.google.com/app/bb26c810088375e2