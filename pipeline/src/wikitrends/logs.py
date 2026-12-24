"""JSON-lines logging with run context and secret redaction.

Every record carries ``ts``, ``level``, ``run_id``, ``step``, ``event`` and any structured fields
passed via ``extra={"fields": {...}}`` or the :func:`log_event` helper.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, TextIO

REDACTED = "***"
_SECRET_KEY = re.compile(r"(token|secret|password|passwd|authorization|api[_-]?key|cookie)", re.I)

_run_id: ContextVar[str | None] = ContextVar("run_id", default=None)
_step: ContextVar[str | None] = ContextVar("step", default=None)
_secret_values: set[str] = set()

LOGGER_NAME = "wikitrends"


MIN_SECRET_LENGTH = 6  # shorter values would redact ordinary words


def register_secret(value: str | None) -> None:
    """Redact this exact value wherever it appears in log output (ignores very short values)."""
    if value and len(value) >= MIN_SECRET_LENGTH:
        _secret_values.add(value)


def clear_registered_secrets() -> None:
    _secret_values.clear()


def set_run_id(run_id: str | None) -> None:
    _run_id.set(run_id)


def current_run_id() -> str | None:
    return _run_id.get()


@contextmanager
def step(name: str) -> Iterator[None]:
    """Tag log lines emitted inside the block with ``step=name``."""
    token = _step.set(name)
    try:
        yield
    finally:
        _step.reset(token)


def redact(value: Any, key: str | None = None) -> Any:
    """Recursively redact secret-like keys and registered secret values."""
    if key is not None and _SECRET_KEY.search(key):
        return REDACTED
    if isinstance(value, Mapping):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value


def _redact_text(text: str) -> str:
    for secret in _secret_values:
        if secret in text:
            text = text.replace(secret, REDACTED)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "run_id": _run_id.get(),
            "step": _step.get(),
            "event": record.getMessage(),
            "logger": record.name,
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            for k, v in fields.items():
                if k not in payload:
                    payload[str(k)] = v
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(redact(payload), default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> logging.Logger:
    """Install the JSON handler on the ``wikitrends`` logger (idempotent)."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level.upper())
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}" if name else LOGGER_NAME)


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields: Any) -> None:
    logger.log(level, event, extra={"fields": fields})


def register_secrets(values: Iterable[str | None]) -> None:
    for v in values:
        register_secret(v)
