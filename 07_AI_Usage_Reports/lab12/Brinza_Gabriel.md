# AI Assistance During Load Testing

## How I Used AI Assistance

During this development and testing session, I used an AI assistant as an interactive debugging and documentation partner while setting up and running Locust load tests for my API (`TAIP_Visually_Impaired`). Specifically, I used it to:

1. **Diagnose Runtime Errors from Logs:** When `POST /documents/[id]/generate` consistently returned `500 Internal Server Error` during Locust runs despite working in the browser UI, I shared my Docker container logs, Locust terminal output, and FastAPI route/dependency files. The AI helped isolate two underlying backend bugs:
   * A missing `study_material_repository` argument in `get_document_service` inside `app/modules/generation/dependencies.py` (`TypeError`).
   * An `AttributeError` in `app/modules/generation/routes.py` where `document.pages` was checked instead of `document.text` and `document.page_count`.
2. **Generate Code Fixes:** After identifying the root causes in the tracebacks, I asked the AI to rewrite the affected backend files (`dependencies.py` and `routes.py`) and refine `load_tests/locustfile.py` to log detailed HTTP failure responses.
3. **Troubleshoot Environment & Shell Setup:** When `GET /documents` failed with `401 Unauthorized` due to missing environment variables across terminal sessions, I used the AI to clarify how to export the bearer token and seeded test IDs in my CLI environment.
4. **Produce Project Documentation:** Once the load test ran cleanly, I had the AI draft `load_tests/README.md` summarizing the Swagger authentication flow, environment seeding commands, Locust execution flags, and HTML report output.

---

## Advantages

* **Faster Root-Cause Isolation:** Pasting raw Docker and Uvicorn stack traces allowed me to pinpoint exact file names, line numbers, and mismatched attributes (`document.pages` vs. `document.text`) much faster than manually tracing every dependency layer.
* **End-to-End Context Retention:** Because the assistant kept track of the `locustfile.py`, FastAPI routes, Pydantic schemas, and background worker tasks (`taip_worker`) across turns, each fix built directly on the previous step.
* **Improved Error Visibility:** Updating `locustfile.py` with `catch_response=True` and explicit status/body logging immediately exposed hidden error details that were otherwise masked by generic Locust failure counts.

---

## Disadvantages & Limitations

* **Initial Assumptions Without Full Code Context:** Before I shared `routes.py` and `dependencies.py`, the AI initially suspected payload formatting or query-vs-body mismatches in Locust rather than the backend `TypeError` and `AttributeError` bugs.
* **Shell & Timezone Mismatches:** Some early CLI suggestions assumed PowerShell syntax (`$env:...`) while I was running Bash-style commands (`export` / `eval`), and container log timestamps were in UTC (`16:xx`) while my local machine clock was in EET (`18:xx`), requiring manual adjustment when filtering logs.
* **Iterative Trial-and-Error Still Required:** Fixing one backend exception (`TypeError` in `dependencies.py`) revealed the next hidden bug (`AttributeError` in `routes.py`), meaning I still had to rebuild containers, re-run tests, and verify each step myself.

Gemini Chat URL: https://gemini.google.com/app/6cdcafe99c3c168a