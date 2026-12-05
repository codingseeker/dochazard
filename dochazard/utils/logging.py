"""Structured logging for DocHazard."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

__all__ = ["configure_logging", "get_logger"]

_LOGGERS = {"critical", "error", "warning", "info", "debug"}
_FORMATS = {"text", "json"}


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per log record."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        for key, value in record.__dict__.items():
            if key.startswith("dh_") and isinstance(value, (str, int, float, bool)):
                payload[key[3:]] = value
        return json.dumps(payload, ensure_ascii=False, sort_keys=True)


class TextFormatter(logging.Formatter):
    """Compact, human-readable log format."""

    def __init__(self) -> None:
        super().__init__("%(levelname)s %(name)s: %(message)s")


def _normalise_level(level: str) -> int:
    normalised = level.strip().lower()
    if normalised not in _LOGGERS:
        raise ValueError(f"unknown log level: {level!r}")
    return int(getattr(logging, normalised.upper()))


def configure_logging(
    *,
    level: str = "WARNING",
    format: str = "text",
    quiet: bool = False,
    verbose: bool = False,
) -> None:
    """Configure the ``dochazard`` logger tree.

    ``quiet`` takes precedence over ``verbose``.  Logs go to stderr so that
    machine-readable command output on stdout stays clean.
    """

    if format not in _FORMATS:
        raise ValueError(f"unknown log format: {format!r}")
    if quiet and verbose:
        raise ValueError("quiet and verbose are mutually exclusive")

    if quiet:
        resolved_level = logging.ERROR
    elif verbose:
        resolved_level = logging.DEBUG
    else:
        resolved_level = _normalise_level(level)

    logger = logging.getLogger("dochazard")
    logger.handlers.clear()
    logger.setLevel(resolved_level)
    logger.propagate = False

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(resolved_level)
    handler.setFormatter(JsonFormatter() if format == "json" else TextFormatter())
    logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced DocHazard logger."""

    if name == "dochazard" or name.startswith("dochazard."):
        return logging.getLogger(name)
    return logging.getLogger(f"dochazard.{name}")
