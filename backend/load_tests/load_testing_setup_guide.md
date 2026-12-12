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
locust -f load_tests/locustfile.py --host http://localhost:8000 --headless -u 10 -r 2 -t 1m --html=load_tests/report.html
```

### Command Flags Explained

* `-f load_tests/locustfile.py`: Path to the Locust test definition.
* `--host http://localhost:8000`: Target API base URL.
* `--headless`: Runs Locust in CLI mode without launching the web UI.
* `-u 10`: Simulates **10 concurrent users**.
* `-r 2`: Spawns **2 users per second** until reaching 10 users.
* `-t 1m`: Runs the test for **1 minute**.
* `--html=load_tests/report.html`: Exports the complete test summary and charts to an HTML file.

## Step 4: View the Results

Once the 1-minute run completes, open the generated HTML report in any web browser:

```text
load_tests/report.html
```

The report includes request counts, failure rates, response time percentiles (`50%`, `95%`, `99%`), throughput (`req/s`), and any recorded errors.