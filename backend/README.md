## Endpoint testing using Swagger UI
- În `backend/`: python main.py
- În browser:    localhost:8000/docs

## venv activation on Windows
- cd backend
- .venv\Scripts\Activate.ps1

## Test Driven Development
- `python -m pytest tests/unit/test_flashcard.py -v`

## Lesson quizzes
`GET /quiz/documents/{document_id}/progress` reports the student's lesson counts.
Each quiz serves one pass through the lesson, with due cards first. Reviews and
skips are saved, but only reviews change the FSRS schedule. Students can leave
or end a quiz and resume it later. `GET /quiz/documents/{document_id}/open-session`
returns the unfinished quiz and its saved activity when at least one card has
been reviewed or skipped and there are cards left.
Finishing the last card completes the quiz. Starting over only replaces the
unfinished quiz for that lesson. Review intervals are calculated without fuzz
so students can see the interval before grading a card.

Re-run the schema setup below to add quiz resume to an existing database.

## Lesson list
`GET /documents` lists the signed-in student's lessons newest first (id, title,
filename, status, uploaded_at, page_count); `?status=` filters by processing
status. `GET /documents/{document_id}` returns a lesson only when it belongs to
the student, 404 otherwise.

## Local PostgreSQL setup
Generated summaries and flashcards are stored in PostgreSQL.

1. Create a login role and a database (once, as a PostgreSQL superuser):
   ```bash
   psql -d postgres -c "CREATE ROLE taip_flashcards LOGIN PASSWORD 'choose-a-password';"
   createdb -O taip_flashcards taip_flashcards_dev
   ```
2. Create the tables (re-run this step after pulling schema changes):
   ```bash
   PGPASSWORD='choose-a-password' psql --single-transaction -v ON_ERROR_STOP=1 \
       -h 127.0.0.1 -U taip_flashcards \
       -d taip_flashcards_dev -f app/database/create_database.sql
   ```
3. Put the connection settings in `backend/.env` (gitignored):
   ```
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=taip_flashcards_dev
   DB_USER=taip_flashcards
   DB_PASSWORD=choose-a-password
   ```
   
Authentication and administration
The application uses PostgreSQL-backed authentication instead of mock authentication.
Features
A single pre-created administrator account; administrator registration is disabled.
Student and validator registration, with validator accounts requiring administrator approval before sign-in.
Administrator dashboard at `/admin` for approving validators, blocking and unblocking students and validators, and filtering accounts.
Read-only database explorer covering all 15 application tables; password hashes and session token hashes are hidden.
Hashed passwords, authenticated sessions, role-based access control, document ownership checks and session revocation when an account is blocked.
Setup after pulling the changes
If your local PostgreSQL database is already initialized, run the following commands from `backend/`, with the Python virtual environment activated:
Apply the database migration:
```powershell
   psql -W --single-transaction -v ON_ERROR_STOP=1 -h 127.0.0.1 -U taip_flashcards -d taip_flashcards_dev -f app/database/admin_migration.sql
   ```
Enter your PostgreSQL password when prompted. If your database connection settings differ, use the values from `backend/.env`. For a fresh database, follow the existing Local PostgreSQL setup above instead.
Configure the pre-created administrator account:
```powershell
   python -m app.modules.admin.seed_admin
   ```
This sets the local administrator credentials to:
Username	Password
`admin`	`admin`
These credentials are for local development only. Running the seed command again resets the administrator password and revokes its existing sessions.
Run the backend and frontend as usual:
```powershell
   # From backend/
   python main.py
   ```
```powershell
   # From frontend/ in a separate terminal
   npm run dev
   ```
Sign in at http://localhost:5173. Administrators are redirected to `/admin`.
No database recreation or additional dependencies are required for an existing installation. Previously mocked users must register again, as their accounts were not stored in PostgreSQL. Existing database records are preserved.
Testing
Register a student and verify immediate access.
Register a validator and verify that sign-in is denied until approval.
Approve, block and unblock accounts in the administrator dashboard.
Verify that blocked accounts cannot sign in or reuse previously issued session tokens.
Check that non-administrators cannot access administrator endpoints.
Inspect the application tables using the database explorer.
Verify the Authentication and Administration endpoints in Swagger UI.
