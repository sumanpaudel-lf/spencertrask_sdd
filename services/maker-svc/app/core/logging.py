import json
import logging
import sys

from ..config import settings

# Structured JSON logs, one per line, with a per-request correlation id. Never log raw company
# descriptions or pitch-deck text — ids/tier/counts/timings only.
_ALLOWED_FIELDS = ("company_id", "correlation_id", "operation", "tier", "node_id", "count", "duration_ms", "detail")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {
            "service": settings.service_name,
            "level": record.levelname.lower(),
            "message": record.getMessage(),
        }
        for field in _ALLOWED_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                base[field] = value
        return json.dumps(base, default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level)
    for noisy in ("httpx", "httpcore", "botocore", "strands"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
