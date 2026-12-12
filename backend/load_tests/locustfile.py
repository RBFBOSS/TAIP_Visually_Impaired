import logging
import os
from locust import HttpUser, between, task

logger = logging.getLogger(__name__)

AUTH_TOKEN = os.getenv("LOADTEST_BEARER_TOKEN", "")
DOCUMENT_ID = os.getenv("LOADTEST_DOCUMENT_ID", "")
FLASHCARD_ID = os.getenv("LOADTEST_FLASHCARD_ID", "")
SESSION_ID = os.getenv("LOADTEST_QUIZ_SESSION_ID", "")


class VisuallyImpairedStudentUser(HttpUser):
    wait_time = between(1.5, 4.0)

    def on_start(self):
        self.headers = {}
        if AUTH_TOKEN:
            self.headers["Authorization"] = f"Bearer {AUTH_TOKEN}"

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
        if not SESSION_ID:
            return
        resp = self.client.get(
            f"/quiz/sessions/{SESSION_ID}/next-card",
            headers=self.headers,
            name="/quiz/sessions/[id]/next-card",
        )
        if resp.status_code == 200 and FLASHCARD_ID:
            self.client.post(
                f"/quiz/sessions/{SESSION_ID}/reviews",
                json={
                    "flashcard_id": FLASHCARD_ID,
                    "rating": 3,
                    "response_latency_ms": 1200,
                    "time_spent_ms": 2500,
                },
                headers=self.headers,
                name="/quiz/sessions/[id]/reviews",
            )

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
            if not DOCUMENT_ID:
                return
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