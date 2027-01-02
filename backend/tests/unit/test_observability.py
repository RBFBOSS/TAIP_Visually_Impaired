import asyncio
import importlib
import io
import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from prometheus_client import REGISTRY
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.core import logging as app_logging
from app.core import metrics
from app.core.config import settings
from app.database import connection
from app.modules.generation import tasks as generation_tasks

EMAIL = "ana@example.com"


def _format(record: logging.LogRecord, service: str = "api", production: bool = True) -> str:
    """Pass one record through the handler that ``configure_logging`` installs."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(app_logging.AccessFilter())
    handler.addFilter(app_logging.ServiceFilter(service))
    handler.setFormatter(app_logging.JsonFormatter() if production else app_logging.TextFormatter())
    handler.handle(record)
    return stream.getvalue()


def _access_record(path: str, status: int) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d',
        ("203.0.113.9", "GET", path, "1.1", status), None,
    )


def test_access_log_has_no_visitor_address_or_query_string():
    line = _format(_access_record(f"/api/documents?user={EMAIL}", 200))

    assert "203.0.113.9" not in line
    assert "user=" not in line
    assert EMAIL not in line
    fields = json.loads(line)
    assert fields["path"] == "/api/documents"
    assert (fields["method"], fields["status"], fields["service"]) == ("GET", 200, "api")
    assert fields["message"] == '- - "GET /api/documents HTTP/1.1" 200'


def test_plain_text_access_log_also_drops_visitor_address_and_query():
    line = _format(_access_record("/api/quiz?token=secret", 404), production=False)

    assert "203.0.113.9" not in line
    assert "token" not in line
    assert line.endswith('- - "GET /api/quiz HTTP/1.1" 404\n')


def test_emails_are_masked_in_message_and_exception():
    error = RuntimeError(f"duplication: Key (email)=({EMAIL}) already exists.")
    record = logging.LogRecord("app.x", logging.ERROR, __file__, 1, "Failed for Bob@Example.org", None,
                               exc_info=(type(error), error, None))

    for production in (True, False):
        line = _format(record, production=production)
        assert EMAIL not in line
        assert "Bob@Example.org" not in line
        assert "[email]" in line
        assert "Key (email)=([email])" in line


def test_json_in_production_and_text_in_development(monkeypatch):
    formatter = lambda: app_logging.build_config("worker")["formatters"]["default"]

    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert formatter()["()"] is app_logging.JsonFormatter

    monkeypatch.setattr(settings, "APP_ENV", "development")
    assert formatter()["()"] is app_logging.TextFormatter


def test_config_honours_log_level_and_routes_uvicorn_and_arq_to_root(monkeypatch):
    monkeypatch.setattr(settings, "LOG_LEVEL", "warning")
    config = app_logging.build_config("worker")

    assert config["root"] == {"level": "WARNING", "handlers": ["default", "metrics"]}
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "arq"):
        assert config["loggers"][name] == {"handlers": [], "level": "WARNING", "propagate": True}
    assert config["handlers"]["default"]["stream"] == "ext://sys.stdout"


def test_configure_logging_replaces_its_own_handler_instead_of_adding_one():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        app_logging.configure_logging("api")
        app_logging.configure_logging("api")
        assert len(root.handlers) == 2
        assert {type(h).__name__ for h in root.handlers} == {"StreamHandler", "CountingHandler"}
    finally:
        root.handlers = saved_handlers
        root.setLevel(saved_level)


def _counted(level: str, service: str = "api") -> float:
    return REGISTRY.get_sample_value(
        "app_log_records_total", {"service": service, "level": level}
    ) or 0.0


def test_log_lines_are_counted_per_level_and_service():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    before_warning, before_info = _counted("warning"), _counted("info")
    try:
        app_logging.configure_logging("api")
        logging.getLogger("app.test").warning(f"Problem for {EMAIL}")
        logging.getLogger("app.test").info("All good")
    finally:
        root.handlers = saved_handlers
        root.setLevel(saved_level)

    assert _counted("warning") == before_warning + 1
    assert _counted("info") == before_info + 1
    assert _counted("warning", service="worker") == 0


def _run_request(route, status=200, app_raises=False):
    async def inner_app(scope, receive, send):
        if app_raises:
            raise RuntimeError("boom")
        await send({"type": "http.response.start", "status": status})
        await send({"type": "http.response.body", "body": b"ok"})

    scope = {"type": "http", "method": "GET", "path": "/api/documents/123"}
    if route is not None:
        scope["route"] = SimpleNamespace(path=route)
    middleware = metrics.RequestMetricsMiddleware(inner_app)

    async def noop(_message):
        pass

    asyncio.run(middleware(scope, noop, noop))


def _requests(route: str, status: str) -> float:
    return REGISTRY.get_sample_value(
        "api_http_requests_total", {"method": "GET", "route": route, "status": status}
    ) or 0.0


def test_requests_are_counted_by_route_template_not_raw_path():
    before = _requests("/api/documents/{document_id}", "200")

    _run_request("/api/documents/{document_id}")

    assert _requests("/api/documents/{document_id}", "200") == before + 1


def test_unknown_paths_are_grouped_and_failures_count_as_500():
    before_unmatched = _requests("unmatched", "404")
    before_failed = _requests("unmatched", "500")

    _run_request(None, status=404)
    with pytest.raises(RuntimeError, match="boom"):
        _run_request(None, app_raises=True)

    assert _requests("unmatched", "404") == before_unmatched + 1
    assert _requests("unmatched", "500") == before_failed + 1


def test_metrics_server_is_off_by_default(monkeypatch):
    monkeypatch.setattr(settings, "METRICS_PORT", 0)

    metrics.start_server("api")

    assert metrics._server_started is False


def test_each_service_exports_only_the_gauges_it_measures(monkeypatch):
    started = []
    monkeypatch.setattr(settings, "METRICS_PORT", 9100)
    monkeypatch.setattr(metrics, "_server_started", False)
    monkeypatch.setattr(metrics, "start_http_server", lambda port, addr: started.append(port))
    removed = []
    try:
        metrics.start_server("worker")
        removed.append(REGISTRY.get_sample_value("worker_queue_size"))
        removed.append(REGISTRY.get_sample_value("api_database_up"))
    finally:
        for gauge in metrics.GAUGES_OF["api"]:
            REGISTRY.register(gauge)
    assert started == [9100]
    assert metrics._server_started is True
    # The worker keeps its own gauges and no longer exports the API's.
    assert removed[0] is not None
    assert removed[1] is None


class _AsyncRedis:
    def __init__(self, size: int):
        self.size = size

    async def zcard(self, name: str) -> int:
        return self.size


def test_queue_size_reads_the_workers_async_redis_client():
    assert asyncio.run(metrics.queue_size(_AsyncRedis(3))) == 3


def _run_watch(probe) -> None:
    async def run():
        task = asyncio.create_task(metrics.watch(metrics.QUEUE_SIZE, probe, 0.01))
        for _ in range(500):
            await asyncio.sleep(0.01)
            if metrics.QUEUE_SIZE._value.get() == 5:
                break
        task.cancel()

    asyncio.run(run())


def test_watch_updates_a_gauge_from_an_async_probe():
    async def probe():
        return 5

    metrics.QUEUE_SIZE.set(0)
    _run_watch(probe)

    assert metrics.QUEUE_SIZE._value.get() == 5


def test_watch_sets_the_gauge_to_zero_when_the_probe_fails():
    async def broken():
        raise RuntimeError("database down")

    metrics.QUEUE_SIZE.set(4)
    _run_watch(broken)

    assert metrics.QUEUE_SIZE._value.get() == 0


def _jobs(outcome: str) -> float:
    return REGISTRY.get_sample_value("generation_jobs_total", {"outcome": outcome}) or 0.0


async def _generate_for_document(**kwargs):
    return {"id": 1}


def _run_job(monkeypatch, fails: bool = False):
    service = MagicMock()
    service.generate_for_document = _generate_for_document
    if fails:
        async def _fail(**kwargs):
            raise RuntimeError("model unavailable")
        service.generate_for_document = _fail
    monkeypatch.setattr(generation_tasks, "build_generation_service", lambda session: service)
    ctx = {"job_id": "job-1", "session_maker": MagicMock, "redis": None}

    async def run():
        return await generation_tasks.generate_study_material_task(
            ctx,
            "3f2a8f1e-0000-4000-8000-000000000001",
            "3f2a8f1e-0000-4000-8000-000000000002",
        )

    if fails:
        with pytest.raises(RuntimeError, match="model unavailable"):
            asyncio.run(run())
    else:
        assert asyncio.run(run())["status"] == "completed"


def test_successful_generation_job_is_counted(monkeypatch):
    before = _jobs("success")

    _run_job(monkeypatch)

    assert _jobs("success") == before + 1
    assert _jobs("failure") == 0


def test_failed_generation_job_is_counted_and_still_raises(monkeypatch):
    before = _jobs("failure")

    _run_job(monkeypatch, fails=True)

    assert _jobs("failure") == before + 1


def _duplicate_email_error(hide_parameters: bool) -> str:
    engine = create_engine("sqlite:///:memory:", hide_parameters=hide_parameters)
    insert = text("INSERT INTO users (email) VALUES (:email)")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (email VARCHAR(200) UNIQUE)"))
        connection.execute(insert, {"email": EMAIL})
    with pytest.raises(IntegrityError) as failure:
        with engine.begin() as connection:
            connection.execute(insert, {"email": EMAIL})
    return str(failure.value)


def test_database_errors_leave_out_row_values_outside_development():
    assert EMAIL in _duplicate_email_error(hide_parameters=False)
    assert EMAIL not in _duplicate_email_error(hide_parameters=True)


def test_app_engine_hides_parameters_outside_development(monkeypatch):
    try:
        monkeypatch.setattr(settings, "APP_ENV", "production")
        assert importlib.reload(connection).engine.hide_parameters is True
    finally:
        monkeypatch.setattr(settings, "APP_ENV", "development")
        importlib.reload(connection)
