"""Generates the two provisioned dashboards (run from the repository root):

    python3 observability/grafana/dashboards/build_dashboards.py

Writes overview.json (public) and logs.json next to this file."""

import json
from pathlib import Path

PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
OUT = Path(__file__).resolve().parent

TIMESERIES_OPTIONS = {
    "legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
    "tooltip": {"mode": "multi", "sort": "none"},
}
TIMESERIES_FIELD = {
    "defaults": {
        "color": {"mode": "palette-classic"},
        "custom": {"lineWidth": 1, "fillOpacity": 10, "showPoints": "never", "spanNulls": True},
    },
    "overrides": [],
}


def shell(title, uid, description, panels, variables=None, refresh="30s"):
    return {
        "uid": uid,
        "title": title,
        "description": description,
        "tags": ["TAIP"],
        "timezone": "browser",
        "editable": True,
        "graphTooltip": 1,
        "id": None,
        "links": [],
        "refresh": refresh,
        "schemaVersion": 41,
        "version": 1,
        "annotations": {
            "list": [
                {
                    "builtIn": 1,
                    "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                    "enable": True,
                    "hide": True,
                    "iconColor": "rgba(0, 211, 255, 1)",
                    "name": "Annotations & Alerts",
                    "type": "dashboard",
                }
            ]
        },
        "time": {"from": "now-24h", "to": "now"},
        "timepicker": {"refresh_intervals": ["5m", "15m", "30m", "1h"]},
        "templating": {"list": variables or []},
        "panels": panels,
    }


def status_panel(pid, title, expr, x, y, w, extra=None):
    field = {
        "defaults": {
            "color": {"mode": "thresholds"},
            "mappings": [
                {
                    "type": "value",
                    "options": {"0": {"text": "Down", "color": "red"}, "1": {"text": "Up", "color": "green"}},
                }
            ],
            "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]},
            "noValue": "Down",
        },
        "overrides": [],
    }
    if extra:
        extra(field)
    return {
        "id": pid,
        "type": "stat",
        "title": title,
        "datasource": PROM,
        "gridPos": {"h": 4, "w": w, "x": x, "y": y},
        "targets": [{"refId": "A", "expr": expr, "instant": True, "range": False}],
        "options": {
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "colorMode": "value",
            "graphMode": "none",
            "justifyMode": "auto",
            "textMode": "value",
            "wideLayout": True,
        },
        "fieldConfig": field,
    }


def timeseries(pid, title, expr, legend, x, y, w, h, unit="short", min_value=0, datasource=PROM):
    field = json.loads(json.dumps(TIMESERIES_FIELD))
    field["defaults"]["unit"] = unit
    if min_value is not None:
        field["defaults"]["min"] = min_value
    return {
        "id": pid,
        "type": "timeseries",
        "title": title,
        "datasource": datasource,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [{"refId": "A", "expr": expr, "legendFormat": legend, "range": True}],
        "options": json.loads(json.dumps(TIMESERIES_OPTIONS)),
        "fieldConfig": field,
    }


def count_panel(pid, title, expr, x, y, w, thresholds):
    """Stat panel showing a count with green/orange/red thresholds."""
    def extra(field):
        field["defaults"]["unit"] = "short"
        field["defaults"]["decimals"] = 0
        field["defaults"]["mappings"] = []
        field["defaults"]["noValue"] = "0"
        field["defaults"]["thresholds"] = {
            "mode": "absolute",
            "steps": [{"color": "green", "value": None}] + thresholds,
        }
    return status_panel(pid, title, expr, x, y, w, extra)


def table(pid, title, expr, x, y, w, h, unit="short"):
    return {
        "id": pid,
        "type": "table",
        "title": title,
        "datasource": PROM,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [{"refId": "A", "expr": expr, "instant": True, "range": False, "format": "table"}],
        "transformations": [{"id": "sortBy", "options": {"sort": "desc", "fields": ["Value"]}}],
        "options": {"showHeader": True},
        "fieldConfig": {
            "defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}, "unit": unit, "decimals": 0},
            "overrides": [],
        },
    }


def row(pid, title, y):
    return {
        "id": pid,
        "type": "row",
        "title": title,
        "collapsed": False,
        "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
        "panels": [],
    }


def custom_variable(name, label, values):
    return {
        "name": name,
        "type": "custom",
        "label": label,
        "multi": True,
        "includeAll": True,
        "allValue": ".*",
        "options": [{"text": "All", "value": ".*", "selected": True}]
        + [{"text": v, "value": v, "selected": False} for v in values],
        "current": {"text": ["All"], "value": [".*"]},
        "hide": 0,
        "skipUrlSync": False,
    }


def overview():
    p = []
    p.append(row(1, "Status", 0))
    y = 1
    p.append(status_panel(2, "API", 'up{job="api"}', 0, y, 5))
    p.append(status_panel(3, "Worker", 'up{job="worker"}', 5, y, 5))
    # max() drops the labels, so the fallback 0 below replaces a missing value
    # instead of appearing next to it (PromQL "or" matches on all labels).
    p.append(status_panel(4, "Database", "max(api_database_up) or vector(0)", 10, y, 5))
    p.append(status_panel(5, "Job queue", "max(api_job_queue_up) or vector(0)", 15, y, 5))
    p.append(count_panel(6, "Jobs waiting", "max(worker_queue_size) or vector(0)", 20, y, 4, [
        {"color": "orange", "value": 5}, {"color": "red", "value": 20},
    ]))
    y += 4
    p.append(row(7, "Requests to the API", y))
    y += 1
    p.append(timeseries(8, "Requests per second by status",
                       "sum by (status) (rate(api_http_requests_total[5m]))",
                       "{{status}}", 0, y, 12, 8, unit="reqps"))
    p.append(timeseries(
        9, "Response time (p50 and p95)",
        "histogram_quantile(0.5, sum by (le) (rate(api_http_request_duration_seconds_bucket[5m])))",
        "p50", 12, y, 12, 8, unit="s",
    ))
    p[-1]["targets"].append({
        "refId": "B",
        "expr": "histogram_quantile(0.95, sum by (le) (rate(api_http_request_duration_seconds_bucket[5m])))",
        "legendFormat": "p95", "range": True,
    })
    y += 8
    p.append(table(10, "Requests in the last 24 hours (by route, method and status)",
                   "sum by (route, method, status) (increase(api_http_requests_total[24h]))", 0, y, 24, 8))
    y += 8
    p.append(row(11, "Study-material generation (background jobs)", y))
    y += 1
    p.append(timeseries(12, "Generation jobs per hour, by outcome",
                       'sum by (outcome) (increase(generation_jobs_total[1h]))', "{{outcome}}", 0, y, 12, 8))
    p.append(timeseries(
        13, "Average time of one generation job (last hour)",
        "sum(increase(generation_job_duration_seconds_sum[1h])) / sum(increase(generation_job_duration_seconds_count[1h]))",
        "average", 12, y, 12, 8, unit="s", min_value=None,
    ))
    y += 8
    p.append(row(14, "Logs (counts only; the text is in the Logs dashboard, behind the login)", y))
    y += 1
    p.append(timeseries(
        15, "Warning and error log lines per minute (API and worker)",
        'sum by (service, level) (rate(app_log_records_total{level=~"error|warning|critical"}[5m])) * 60',
        "{{service}} {{level}}", 0, y, 24, 8,
    ))
    y += 8
    p.append(row(16, "Server", y))
    y += 1
    p.append(timeseries(17, "CPU in use", '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)',
                       "busy", 0, y, 8, 8, unit="percent", min_value=None))
    p.append(timeseries(18, "Memory in use",
                       "(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100",
                       "used", 8, y, 8, 8, unit="percent", min_value=None))
    p.append(timeseries(19, "Disk free",
                       'sum(node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs"}) / 1e9',
                       "free", 16, y, 8, 8, unit="GB", min_value=None))
    return shell(
        "Overview", "taip-overview",
        "Status and load of the TAIP demo site, for anyone with the link. It shows counts "
        "and timings only (metrics): no log text, no user accounts, no visitor addresses.",
        p,
    )


def logs():
    level = custom_variable("level", "Level", ["info", "warning", "error", "critical"])
    level["allValue"] = "(info|warning|error|critical)"
    level["options"][0]["value"] = level["allValue"]
    level["current"]["value"] = [level["allValue"]]
    variables = [
        custom_variable("service", "Service", ["api", "worker", "postgres", "redis", "web", "grafana",
                                                "prometheus", "loki", "fluent-bit", "node-exporter"]),
        level,
        {
            "name": "text",
            "type": "textbox",
            "label": "Contains text",
            "query": "",
            "current": {"text": "", "value": ""},
            "hide": 0,
            "skipUrlSync": False,
        },
    ]
    selector = '{job="container", service=~"$service"}'
    p = [
        timeseries(1, "Log lines per minute, by service",
                   f"sum by (service) (count_over_time({selector}[5m]) / 5)", "{{service}}",
                   0, 0, 24, 7, datasource=LOKI),
        {
            "id": 2,
            "type": "logs",
            "title": "Logs",
            "datasource": LOKI,
            "gridPos": {"h": 14, "w": 24, "x": 0, "y": 7},
            "targets": [
                {"refId": "A", "queryType": "range",
                 "expr": selector + ' | json | __error__="" | level=~"$level" |= "$text" '
                         '| line_format "[{{.level}}] {{.logger}}: {{.message}} {{.exception}}"'},
                {"refId": "B", "queryType": "range",
                 "expr": selector + ' |~ "^[^{]" | detected_level=~"$level" |= "$text"'},
            ],
            "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending",
                        "enableLogDetails": True},
        },
    ]
    return shell(
        "Logs", "taip-logs",
        "All log lines of the site, with filters for service, level and text. "
        "Query A shows the API and worker's structured lines; query B shows the plain-text "
        "lines of the other containers.",
        p, variables,
    )


for name, dashboard in (("overview", overview()), ("logs", logs())):
    (OUT / f"{name}.json").write_text(json.dumps(dashboard, indent=2) + "\n")
    print("wrote", OUT / f"{name}.json", "panels:", len(dashboard["panels"]))
