# Administration module — installation and verification

This package contains only changed/new files for the uploaded TAIP_Visually_Impaired snapshot. Extract it into the repository root, preserving the backend/ and frontend/ paths. If teammates have changed the same files, merge instead of blindly overwriting. Keep your existing .env files and database. No new Python or npm dependencies are required.

## 1. Apply the migration

From PowerShell in backend:

```powershell
psql -W --single-transaction -v ON_ERROR_STOP=1 -h 127.0.0.1 -U taip_flashcards -d taip_flashcards_dev -f app/database/admin_migration.sql
```

Enter the PostgreSQL password for taip_flashcards (not your app password). This assumes the existing base schema was already created. On a fresh database use create_database.sql instead. The migration adds the credential columns and auth_sessions table, enforces one admin with a partial unique index, and inserts the administrator if none exists. If multiple old admin rows already exist, the migration intentionally fails rather than deleting any accounts; reconcile them before rerunning.

## 2. Initialize the administrator once

In backend with your Python virtual environment active:

```powershell
python -m app.modules.admin.seed_admin
```

Choose a strong administrator password (12+ characters) when prompted and repeat it. The seeded email is admin@example.com on a fresh database. If an existing admin row already has an email, the script retains it and prints it. Re-running does not overwrite an existing password. No registration is needed or allowed for an admin. Do not put this password into Git, .env, or frontend source code.

## 3. Run the application

In backend: `python main.py`. Keep your existing DB_* environment settings. Supabase is optional for startup; without its credentials PDF uploading is unavailable. Groq is still needed for AI generation.

In frontend, in another PowerShell window:

```powershell
npm install
npm run dev
```

Open http://localhost:5173 and sign in using admin@example.com (or the email printed by the setup script) and the administrator password you just set. The login page redirects administrators to /admin.

## 4. Test all requirements

1. Sign in as admin without registering. The dashboard shows user counts and table counts.
2. Sign out. Register a validator (select Validator). Try signing in: approval required.
3. Sign in as admin. In User management, approve that validator.
4. Sign out; sign in as the validator with their registered password. It should work.
5. Create a student account as well. From the admin dashboard block both accounts. They can no longer sign in or use previously issued tokens. Unblock if needed.
6. Open Database explorer to inspect the application's PostgreSQL tables, including pagination. Credential hashes are deliberately excluded. The viewer is read-only and does not access unrelated databases on the server.
7. Try reaching /admin as a student or validator; this is rejected by UI routing and by the API.
8. In Swagger at http://localhost:8000/docs the Authentication and Administration tags expose the routes. Obtain a token from POST /auth/login; use Authorize with that bearer token.

Automated integration test (runs against configured PostgreSQL, rolls changes back):

```powershell
python -m pytest tests/integration/test_admin_api.py -v
```

## Important compatibility notes

- The previous frontend login was a mock. Previously mocked accounts are not real database accounts; register students and validators again if necessary.
- Legacy user rows with no email or password remain intact; they will appear in the dashboard as legacy accounts. Existing documents remain assigned to their old user IDs, not automatically reassigned to newly registered accounts.
- The UI uses the existing app's accessibility styles and routes. The viewer lists all 15 application tables (14 original and the new auth_sessions table); it intentionally omits password/token hashes.
- The backend validates roles and account status on protected requests, not only in the UI. Passwords use salted PBKDF2-HMAC-SHA256; sessions use randomly generated bearer tokens, with only their hashes stored in PostgreSQL. Use HTTPS and appropriate rate limiting before public deployment.
- This adds real auth, but not a full validator mentorship workflow. Existing validator/student relationships are not changed.
- No live PostgreSQL server or installed frontend dependencies were available in the implementation workspace, so the full integration test and production frontend build must be run locally.
