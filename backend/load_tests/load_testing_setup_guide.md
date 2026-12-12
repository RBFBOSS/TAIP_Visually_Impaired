# Load Testing Setup & Execution Guide

This guide explains how to authenticate, seed test data, and run Locust load tests against the API.

## What This Load Test Evaluates

The test suite (`load_tests/locustfile.py`) simulates realistic concurrent usage by visually impaired students interacting with the platform's core learning workflows under load. Virtual users continuously fetch generated summaries and flashcards (`GET /materials/summary/[id]` and `GET /materials/flashcards/[id]`), progress through spaced-repetition quiz sessions by requesting cards and submitting review ratings (`GET /quiz/sessions/[id]/next-card` and `POST /quiz/sessions/[id]/reviews`), list and poll document processing statuses (`GET /documents` and `GET /documents/[id]/status`), and enqueue asynchronous AI study-material generation jobs (`POST /documents/[id]/generate`). This validates API responsiveness, authentication throughput, database concurrency, and background worker queuing stability under simultaneous traffic.

## Prerequisites

* The backend services (`api`, `worker`, `postgres`, `redis`) are running locally on `http://localhost:8000` (e.g., via `docker compose up -d`).
* `locust` is installed in your Python environment (`pip install locust`).

## Step 1: Obtain an Opaque Bearer Token from Swagger UI

1. Open the interactive Swagger documentation in your browser:

   ```text
   http://localhost:8000/docs
   ```

2. Locate the login endpoint (e.g., `POST /auth/login`), click **Try it out**, enter valid student credentials, and click **Execute**.

3. Copy the returned token string from the response body (e.g., `access_token` or `token`).

## Step 2: Export the Token and Seed Test Data

In a **Bash / Git Bash / WSL** terminal from the project root, set your bearer token and load the seeded test IDs into your current shell session:

```bash
export LOADTEST_BEARER_TOKEN="your-opaque-token-here"
eval "$(python load_tests/seed_test_data.py)"
```

* `LOADTEST_BEARER_TOKEN` authenticates all simulated Locust users.
* `eval "$(python load_tests/seed_test_data.py)"` populates the required test resource environment variables (`LOADTEST_DOCUMENT_ID`, `LOADTEST_FLASHCARD_ID`, `LOADTEST_QUIZ_SESSION_ID`, etc.) in your active terminal session.

*(Note: Because these variables are exported only for the current shell session, re-run these two commands if you open a new terminal.)*

## Step 3: Run the Load Test

In the **same** terminal session where you exported the variables, activate the headless Locust test run:

```bash
locust -f load_tests/locustfile.py --host http://localhost:8000 --headless -u 100 -r 5 -t 5m --html=load_tests/report.html
```

### Command Flags Explained

* `-f load_tests/locustfile.py`: Path to the Locust test definition.
* `--host http://localhost:8000`: Target API base URL.
* `--headless`: Runs Locust in CLI mode without launching the web UI.
* `-u 100`: Simulates **100 concurrent users**.
* `-r 5`: Spawns **5 users per second** until reaching 100 users (approximately 20 seconds).
* `-t 5m`: Runs the test for **5 minutes**.
* `--html=load_tests/report.html`: Exports the complete test summary and charts to an HTML file.


## Step 5: Load Test Results

The following results were recorded using the 100-user, 5-minute Locust run above. Response times are in milliseconds, and percentiles are approximated.

### Aggregated Results

* **Total requests:** 20,305
* **Median response time (P50):** 44 ms
* **P95 response time:** 160 ms
* **P99 response time:** 220 ms
* **P99.9 response time:** 320 ms
* **Maximum response time:** 415 ms

### Results by Endpoint

* `GET /documents`: 2,317 requests; P50 32 ms, P95 89 ms, P99 170 ms, maximum 280 ms.
* `POST /documents/[id]/generate`: 1,560 requests; P50 34 ms, P95 130 ms, P99 190 ms, maximum 397 ms.
* `GET /documents/[id]/status`: 2,316 requests; P50 70 ms, P95 120 ms, P99 180 ms, maximum 415 ms.
* `GET /materials/flashcards/[id]`: 3,925 requests; P50 28 ms, P95 88 ms, P99 160 ms, maximum 270 ms.
* `GET /materials/summary/[id]`: 3,925 requests; P50 27 ms, P95 93 ms, P99 150 ms, maximum 370 ms.
* `POST /quiz/sessions`: 3,131 requests; P50 130 ms, P95 210 ms, P99 280 ms, maximum 380 ms.
* `GET /quiz/sessions/[id]/next-card`: 3,131 requests; P50 31 ms, P95 98 ms, P99 170 ms, maximum 369 ms.

The results show that the aggregated P95 response time was 160 ms and the aggregated P99 was 220 ms during this run. `POST /quiz/sessions` had the highest median response time (130 ms), while `GET /documents/[id]/status` recorded the highest maximum response time (415 ms).

These measurements describe this specific test run and environment. They do not, by themselves, establish production capacity or a service-level objective. Review the Locust HTML report for failure rates, throughput, and recorded errors alongside these latency percentiles.

## Step 4: View the Results

Once the 5-minute run completes, open the generated HTML report in any web browser:

```text
load_tests/report.html
```

The report includes request counts, failure rates, response time percentiles (`50%`, `95%`, `99%`), throughput (`req/s`), and any recorded errors.