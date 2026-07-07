"""Structured JSON logging + per-request tracing.

Every request gets a trace id returned as `X-Trace-Id`, and every log line is structured
JSON. App code logs through `get_logger`, never `print()`.
"""

import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "request_id": request_id_var.get(),
            "message": record.getMessage(),
        }
        for key in ("method", "path", "status", "latency_ms", "tenant_id"):
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        return json.dumps(payload)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    logging.getLogger("botocore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


_logger = get_logger("file_upload.access")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assign a trace id per request, echo it back, and emit one access log line."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Trace-Id"] = request_id
        _logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                "tenant_id": request.headers.get("X-Tenant-Id", "-"),
            },
        )
        return response
