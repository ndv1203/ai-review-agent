"""Structured logging utilities with mandatory run_id and pr_id fields."""

from __future__ import annotations

import json
import logging
import sys
import uuid
from datetime import UTC, datetime
from typing import Any, TextIO


def generate_run_id() -> str:
    """Generate a short, unique run identifier for tracing."""
    return f"run-{uuid.uuid4().hex[:12]}"


class _JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON including run_id and pr_id."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "run_id": getattr(record, "run_id", "unknown"),
            "pr_id": getattr(record, "pr_id", "local"),
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                if key not in payload:
                    payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class _TextLogFormatter(logging.Formatter):
    """Formats log records as readable text including run_id and pr_id."""

    def format(self, record: logging.LogRecord) -> str:
        run_id = getattr(record, "run_id", "unknown")
        pr_id = getattr(record, "pr_id", "local")
        return f"[{record.levelname}] run_id={run_id} pr_id={pr_id} {record.getMessage()}"


class RunLoggerAdapter(logging.LoggerAdapter[logging.Logger]):
    """Logger adapter that attaches run_id and pr_id to every log call."""

    def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
        extra = dict(kwargs.get("extra", {}))
        extra.setdefault("run_id", self.extra["run_id"] if self.extra else "unknown")
        extra.setdefault("pr_id", self.extra["pr_id"] if self.extra else "local")
        kwargs["extra"] = extra
        return msg, kwargs


def configure_logging(
    *,
    level: str = "INFO",
    json_format: bool = True,
    stream: TextIO | None = None,
) -> None:
    """Configure the ai_review package logger to emit structured logs to stderr."""
    package_logger = logging.getLogger("ai_review")
    package_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    package_logger.propagate = False

    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(_JsonLogFormatter() if json_format else _TextLogFormatter())
    package_logger.handlers = [handler]


def get_run_logger(name: str, *, run_id: str, pr_id: str = "local") -> RunLoggerAdapter:
    """Return a logger adapter bound to the current run_id and pr_id."""
    return RunLoggerAdapter(logging.getLogger(name), {"run_id": run_id, "pr_id": pr_id})
