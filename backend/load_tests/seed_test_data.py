import os
import time
import httpx

BASE_URL = os.getenv("LOADTEST_HOST", "http://localhost:8000").rstrip("/")
TOKEN = os.environ["LOADTEST_BEARER_TOKEN"]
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
    doc_data = upload_resp.json()
    doc_id = doc_data["id"]

    for _ in range(15):
        status_resp = client.get(f"/documents/{doc_id}/status")
        status_resp.raise_for_status()
        status_val = status_resp.json().get("status")
        if status_val in {"COMPLETED", "READY", "FAILED", "ERROR"}:
            break
        time.sleep(1)

    flashcards_resp = client.get(f"/materials/flashcards/{doc_id}")
    flashcard_id = ""
    if flashcards_resp.status_code == 200 and flashcards_resp.json():
        flashcard_id = flashcards_resp.json()[0]["id"]

    session_id = ""
    session_resp = client.post("/quiz/sessions", json={"document_id": doc_id})
    if session_resp.status_code in (200, 201):
        session_id = session_resp.json().get("id", "")
    else:
        open_resp = client.get(f"/quiz/documents/{doc_id}/open-session")
        if open_resp.status_code == 200 and open_resp.json():
            session_id = open_resp.json().get("id", "")

print(f'export LOADTEST_DOCUMENT_ID="{doc_id}"')
print(f'export LOADTEST_FLASHCARD_ID="{flashcard_id}"')
print(f'export LOADTEST_QUIZ_SESSION_ID="{session_id}"')