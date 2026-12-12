import logging
import os
from locust import HttpUser, between, task

logger = logging.getLogger(__name__)

AUTH_TOKEN = os.getenv("LOADTEST_BEARER_TOKEN", "")
DOCUMENT_ID = os.getenv("LOADTEST_DOCUMENT_ID", "")
SESSION_ID = os.getenv("LOADTEST_QUIZ_SESSION_ID", "")


class VisuallyImpairedStudentUser(HttpUser):
    wait_time = between(1.5, 4.0)

    def on_start(self):
        self.headers = {}
        if AUTH_TOKEN:
            self.headers["Authorization"] = f"Bearer {AUTH_TOKEN}"
        self.session_id = SESSION_ID

    @task(5)
    def read_study_materials(self):
        if not DOCUMENT_ID:
            return
        self.client.get(
            f"/materials/summary/{DOCUMENT_ID}",
            headers=self.headers,
            name="/materials/summary/[id]",
        )
        self.client.get(
            f"/materials/flashcards/{DOCUMENT_ID}",
            headers=self.headers,
            name="/materials/flashcards/[id]",
        )

    @task(4)
    def quiz_flow(self):
        if not self.session_id:
            return
        with self.client.get(
            f"/quiz/sessions/{self.session_id}/next-card",
            headers=self.headers,
            name="/quiz/sessions/[id]/next-card",
            catch_response=True,
        ) as resp:
            if resp.status_code == 409:
                resp.success()
                if DOCUMENT_ID:
                    new_sess = self.client.post(
                        "/quiz/sessions",
                        json={"document_id": DOCUMENT_ID},
                        headers=self.headers,
                        name="/quiz/sessions",
                    )
                    if new_sess.status_code in (200, 201):
                        new_id = (new_sess.json() or {}).get("id")
                        if new_id:
                            self.session_id = str(new_id)
                return
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}: {resp.text}")
                return
            payload = resp.json() or {}

        card = payload.get("card")
        if card and card.get("flashcard_id"):
            with self.client.post(
                f"/quiz/sessions/{self.session_id}/reviews",
                json={
                    "flashcard_id": card["flashcard_id"],
                    "rating": "GOOD",
                    "response_latency_ms": 1200,
                    "time_spent_ms": 2500,
                },
                headers=self.headers,
                name="/quiz/sessions/[id]/reviews",
                catch_response=True,
            ) as rev_resp:
                if rev_resp.status_code in (200, 201, 409):
                    rev_resp.success()
                else:
                    rev_resp.failure(f"HTTP {rev_resp.status_code}: {rev_resp.text}")
        elif DOCUMENT_ID:
            new_sess = self.client.post(
                "/quiz/sessions",
                json={"document_id": DOCUMENT_ID},
                headers=self.headers,
                name="/quiz/sessions",
            )
            if new_sess.status_code in (200, 201):
                new_id = (new_sess.json() or {}).get("id")
                if new_id:
                    self.session_id = str(new_id)

    @task(3)
    def list_and_poll_documents(self):
        self.client.get(
            "/documents",
            headers=self.headers,
            name="/documents",
        )
        if DOCUMENT_ID:
            self.client.get(
                f"/documents/{DOCUMENT_ID}/status",
                headers=self.headers,
                name="/documents/[id]/status",
            )

    @task(1)
    def enqueue_generation(self):
        if not DOCUMENT_ID:
            return
        with self.client.post(
            f"/documents/{DOCUMENT_ID}/generate",
            params={"fromPage": 1, "toPage": 1, "forceRegenerate": "false"},
            headers=self.headers,
            name="/documents/[id]/generate",
            catch_response=True,
        ) as resp:
            if resp.status_code == 202:
                resp.success()
            else:
                logger.error(
                    "Generate failed (%s): %s",
                    resp.status_code,
                    resp.text,
                )
                resp.failure(f"HTTP {resp.status_code}: {resp.text}")
        with self.client.post(
            f"/documents/{DOCUMENT_ID}/generate",
            json={
                "start_page": 1,
                "end_page": 1,
                "force_regenerate": False,
            },
            headers=self.headers,
            name="/documents/[id]/generate",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 202):
                resp.success()
            else:
                logger.error(
                    "POST /documents/%s/generate failed (%s): %s",
                    DOCUMENT_ID,
                    resp.status_code,
                    resp.text,
                )
                resp.failure(f"HTTP {resp.status_code}: {resp.text}")