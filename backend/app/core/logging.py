"""Structured JSON logging with sensitive-field redaction."""

import logging
import sys
from typing import Any

from pythonjsonlogger.json import JsonFormatter

SENSITIVE_KEYS = {"password", "hashed_password", "token", "access_token", "secret", "aws_secret_access_key"}


class SensitiveDataFilter(logging.Filter):
    """Mask potential credentials or tokens from extra log attributes."""

    def filter(self, record: logging.LogRecord) -> bool:
        for key in list(record.__dict__.keys()):
            if any(s in key.lower() for s in SENSITIVE_KEYS):
                record.__dict__[key] = "***REDACTED***"
        return True


def configure_logging(level: str = "INFO") -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    formatter = JsonFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level", "name": "logger"},
    )
    handler.setFormatter(formatter)
    handler.addFilter(SensitiveDataFilter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(handler)

    for noisy in ("uvicorn.access", "mlflow", "alembic", "apscheduler"):
        logging.getLogger(noisy).setLevel(max(numeric_level, logging.WARNING))


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def sanitize_context(ctx: dict[str, Any]) -> dict[str, Any]:
    return {
        k: ("***REDACTED***" if any(s in k.lower() for s in SENSITIVE_KEYS) else v)
        for k, v in ctx.items()
    }
