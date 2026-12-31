"""Structured JSON logging that never records search text, coordinates or credentials."""

import json
import logging
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlsplit

MIN_SECRET_LENGTH = 12


def secret_parts(url: str) -> set[str]:
    """Return the parts of a provider URL that could be an API key or password."""
    parts = urlsplit(url)
    candidates = [
        parts.username,
        parts.password,
        *parts.path.split("/"),
        *(value for _, value in parse_qsl(parts.query)),
    ]
    return {part for part in candidates if part and len(part) >= MIN_SECRET_LENGTH}


class RedactSecrets(logging.Filter):
    """Removes credentials from messages and tracebacks before they are written."""

    def __init__(self, secrets: set[str]) -> None:
        super().__init__()
        self._secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = self._redact(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = self._redact(logging.Formatter().formatException(record.exc_info))
        return True

    def _redact(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "[redacted]")
        return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_text:
            entry["exception"] = record.exc_text
        return json.dumps(entry, default=str)


def configure_logging(level: str, secrets: set[str]) -> None:
    logger = logging.getLogger("localleaf")
    if not any(isinstance(item.formatter, JsonFormatter) for item in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)

    server_handlers = logging.getLogger("uvicorn").handlers
    for handler in (*logger.handlers, *server_handlers):
        for old in [item for item in handler.filters if isinstance(item, RedactSecrets)]:
            handler.removeFilter(old)
        handler.addFilter(RedactSecrets(secrets))

    # These loggers print complete URLs, which contain locations and may contain API keys.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True
