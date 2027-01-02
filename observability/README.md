# Monitoring: Grafana, Prometheus and logs

Monitoring runs on the same server as the site, next to it, and adds nothing
to the site's own address. Three files bring it to life:

| File | What it does |
|---|---|
| `docker-compose.vps.yml` | The site: API, worker, database, Redis and the web server, now with bounded log files and an internal metrics port |
| `docker-compose.observability.yml` | Prometheus (metrics), Loki (logs), Fluent Bit (sends the Docker log files to Loki), Node exporter (CPU, memory, disk) and Grafana |
| `Caddyfile.vps` | HTTPS for everything on `https://5.222.120.233`, with Grafana under `/grafana/` |

## Addresses

| Who | Address | What they get |
|---|---|---|
| Anyone with the link | `https://5.222.120.233/grafana/public-dashboards/<token>` | The **Overview** dashboard, no login needed |
| The team, with the shared read-only login | `https://5.222.120.233/grafana/login` | The **Overview** and **Logs** dashboards, all log lines |
| You, with the admin login | the same | Everything, including editing dashboards and users |

The site itself stays at `https://5.222.120.233/`. A plain `http://` address is
redirected to `https://`, and `http://5.222.120.233/grafana` likewise.

The certificate is issued by Let's Encrypt directly for the IP address, so no
domain name is needed. Caddy renews it by itself every few days.

## Setting it up on the server

1. In the server's `.env` (the folder with the Compose files) add:

   ```
   COMPOSE_FILE=docker-compose.vps.yml:docker-compose.observability.yml
   GRAFANA_ADMIN_PASSWORD=<long random password>
   GRAFANA_TEAM_PASSWORD=<long random password>
   ```

   Two passwords can be generated with `openssl rand -base64 24` each. They stay
   in `.env`, which is not in git.

2. Start everything: `docker compose up -d --build`

3. Run `python3 observability/grafana/setup.py --env-file .env`. It creates the
   public link, the shared team login and the space for visitors without a
   login, and prints the public link. Running it again later is harmless, for
   example after changing a password or the Overview dashboard.

To see the passwords on the server: `grep GRAFANA /root/taip/.env`.

## What is public, and what is not

- The public link shows one dashboard with numbers only: request counts,
  response times, job counts, server load and how many warning or error log
  lines were written. No log text, no accounts, no visitor addresses.
- Grafana's public links only work when anonymous access is switched on. To keep
  that safe, visitors without a login are placed in a separate organization
  named **Public**, which holds the Overview dashboard and the metrics source
  and nothing else. The log store (Loki) does not exist there, so no log can be
  read without a login. Grafana also runs only the queries saved in that
  dashboard for them.
- They can still type their own queries against the metrics (aggregated numbers
  such as request counts). Nothing personal is stored in those metrics.
- The full Grafana, with all log lines, needs a login. The team login is
  read-only; only the admin login can change things. Nobody can sign up.
- Prometheus and Loki have no public address at all. Prometheus' own web page is
  reachable only from the server itself:

  ```
  ssh -L 9090:127.0.0.1:9090 root@5.222.120.233
  ```

  then open `http://127.0.0.1:9090` in a browser on your computer.

## What the logs contain

- The API and worker write one JSON object per line: time, level, logger name,
  service, message. The other containers keep their usual plain-text lines.
- Every line carries the name of its service (`api`, `worker`, `postgres`,
  `redis`, `web`, ...), which is the filter in the Logs dashboard.
- Access lines name the method, the path and the status, but never the
  visitor's address or the query string.
- E-mail addresses are replaced by `[email]`, and outside development the
  database never puts row values into error messages.
- Docker keeps at most 3 files of 10 MB per container, Loki keeps logs for 7
  days, and Prometheus keeps metrics for 15 days or 1 GB.

The backend writes its metrics to an internal port (9100) that only Prometheus
can reach. It is not routed through the web server, so `/api/metrics` does not
exist. To switch metrics off, remove `METRICS_PORT` from the environment in
`docker-compose.vps.yml`.

## Pausing or removing monitoring

- **Pause**: `docker compose stop grafana loki prometheus fluent-bit
  node-exporter`. The site keeps running; `/grafana/` answers with an error.
  `docker compose start` with the same names resumes it.
- **Remove**: set `COMPOSE_FILE=docker-compose.vps.yml` in `.env` and run
  `docker compose up -d`. The Grafana data and the collected logs and metrics
  stay in Docker volumes until they are removed.

## Memory

Every monitoring container has a hard limit, and all of them together use a few
hundred megabytes, which fits next to the site on a 1 GB server. The limits
are in `docker-compose.observability.yml`: Prometheus 200 MB, Grafana 256 MB,
Loki 150 MB, Fluent Bit 48 MB, Node exporter 32 MB. If the server runs out of
memory, the monitoring containers are stopped first, before the site.

## Changing the dashboards

The dashboards are generated from one script:

```
python3 observability/grafana/dashboards/build_dashboards.py
```

Grafana picks up the result in the main organization within 30 seconds. Then
run `setup.py` again to update the public copy of the Overview dashboard. To
edit a dashboard in the browser instead, log in as admin; file provisioning
would overwrite such changes at the next start, so copy them back into the
script.

## Metrics recorded by the backend

| Metric | Meaning |
|---|---|
| `api_http_requests_total` | Requests handled, by method, route pattern and status |
| `api_http_request_duration_seconds` | Time spent per request, by method and route pattern |
| `api_database_up`, `api_job_queue_up` | 1 when the API can reach the database and the job queue |
| `generation_jobs_total` | Study-material generation jobs, by outcome (`success` or `failure`) |
| `generation_job_duration_seconds` | Time spent on generation jobs |
| `worker_queue_size` | Jobs waiting for the worker or being run by it |
| `app_log_records_total` | Log lines written, by service and level |
