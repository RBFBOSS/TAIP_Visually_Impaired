"""Logging setup shared by the API and the background worker.

Production writes one JSON object per line so that log queries can filter on
fields such as ``level`` or ``status``; development keeps plain text. Visitor
addresses and query strings are left out of access logs, and e-mail addresses
are masked in every line. Log lines are also counted per level as a metric.
"""

import json
import logging
import logging.config
import re
import time
from datetime import UTC, datetime
from typing import Any

from prometheus_client import Counter

from app.core.config import settings

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

LOG_RECORDS = Counter(
    "app_log_records_total",
    "Log lines written by the application, by level.",
    ("service", "level"),
)


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname.lower(),
            "logger": record.name,
            "service": getattr(record, "service", "unknown"),
            "message": record.getMessage(),
        }
        for field in ("method", "path", "status"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return EMAIL_PATTERN.sub("[email]", json.dumps(payload))


class TextFormatter(logging.Formatter):
    """Plain text with a UTC timestamp, using the same field order as the JSON."""

    def __init__(self) -> None:
        super().__init__(
            "%(asctime)s %(levelname)s [%(service)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        self.converter = time.gmtime

    def format(self, record: logging.LogRecord) -> str:
        return EMAIL_PATTERN.sub("[email]", super().format(record))


class AccessFilter(logging.Filter):
    """Drops the visitor address and the query string from uvicorn access records.

    uvicorn logs ``client_addr - "METHOD path?query HTTP/version" status`` with
    positional arguments, so the arguments are rewritten in place.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if record.name == "uvicorn.access" and isinstance(args, tuple) and len(args) == 5:
            _, method, path, http_version, status = args
            path = str(path).split("?", 1)[0]
            record.args = ("-", method, path, http_version, status)
            record.method, record.path, record.status = method, path, status
        return True


class ServiceFilter(logging.Filter):
    """Tags every record with the service name given to :func:`configure_logging`."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def filter(self, record: logging.LogRecord) -> bool:
        record.service = self.service
        return True


class CountingHandler(logging.Handler):
    """Counts log lines per level as a Prometheus metric, without writing them.

    The count can then be shown on the public dashboard, where the log text
    itself must stay behind a login.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            LOG_RECORDS.labels(record.service, record.levelname.lower()).inc()
        except Exception:  # never let logging break the application
            self.handleError(record)


def build_config(service: str) -> dict[str, Any]:
    """Return the logging configuration for the given service."""
    level = settings.LOG_LEVEL.upper()
    formatter: dict[str, Any] = (
        {"()": JsonFormatter} if settings.APP_ENV == "production" else {"()": TextFormatter}
    )
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "access": {"()": AccessFilter},
            "service": {"()": ServiceFilter, "service": service},
        },
        "formatters": {"default": formatter},
        "handlers": {
            "default": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "default",
                "filters": ["access", "service"],
            },
            "metrics": {
                "()": CountingHandler,
                "filters": ["service"],
            },
        },
        # uvicorn and arq install their own handlers; route their records to the
        # root handler instead so every line has the same format.
        "root": {"level": level, "handlers": ["default", "metrics"]},
        "loggers": {
            "uvicorn": {"handlers": [], "level": level, "propagate": True},
            "uvicorn.access": {"handlers": [], "level": level, "propagate": True},
            "uvicorn.error": {"handlers": [], "level": level, "propagate": True},
            "arq": {"handlers": [], "level": level, "propagate": True},
        },
    }


def configure_logging(service: str = "api") -> None:
    """Apply the logging configuration, replacing any previous one.

    Call it at startup time, after uvicorn or arq have applied their own
    configuration, otherwise theirs wins.
    """
    logging.config.dictConfig(build_config(service))
