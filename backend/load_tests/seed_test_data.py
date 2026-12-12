import os
import sys
import time
import httpx

BASE_URL = os.getenv("LOADTEST_HOST", "http://localhost:8000").rstrip("/")
TOKEN = os.getenv("LOADTEST_BEARER_TOKEN")
if not TOKEN:
    sys.exit("Error: LOADTEST_BEARER_TOKEN is not set.")

PDF_PATH = os.getenv("SAMPLE_PDF_PATH", "load_tests/sample.pdf")
headers = {"Authorization": f"Bearer {TOKEN}"}

with httpx.Client(base_url=BASE_URL, headers=headers, timeout=30.0) as client:
    with open(PDF_PATH, "rb") as f:
        upload_resp = client.post(
            "/documents/upload",
            data={"title": "Load Test Study Guide"},
            files={"file": ("sample.pdf", f, "application/pdf")},
        )
    upload_resp.raise_for_status()
    doc_id = upload_resp.json()["id"]

    status_val = None
    for _ in range(30):
        status_resp = client.get(f"/documents/{doc_id}/status")
        status_resp.raise_for_status()
        status_val = status_resp.json().get("status")
        if status_val in {"COMPLETED", "READY", "FAILED", "ERROR"}:
            break
        time.sleep(1)

    if status_val not in {"COMPLETED", "READY"}:
        sys.exit(f"Error: Document {doc_id} did not finish processing (status={status_val}).")

    session_resp = client.post("/quiz/sessions", json={"document_id": doc_id})
    if session_resp.status_code in (200, 201):
        session_id = session_resp.json().get("id", "")
    else:
        open_resp = client.get(f"/quiz/documents/{doc_id}/open-session")
        open_resp.raise_for_status()
        data = open_resp.json() or {}
        session_id = data.get("session", {}).get("id", "")

    flashcard_id = ""
    if session_id:
        next_resp = client.get(f"/quiz/sessions/{session_id}/next-card")
        if next_resp.status_code == 200 and next_resp.json().get("card"):
            flashcard_id = next_resp.json()["card"]["flashcard_id"]

print(f'export LOADTEST_DOCUMENT_ID="{doc_id}"')
print(f'export LOADTEST_FLASHCARD_ID="{flashcard_id}"')
print(f'export LOADTEST_QUIZ_SESSION_ID="{session_id}"')
