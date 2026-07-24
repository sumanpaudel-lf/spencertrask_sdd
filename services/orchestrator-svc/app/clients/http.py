"""Shared httpx.AsyncClient lifecycle + header helpers for downstream service calls.

One client is created on app startup and reused (connection pooling) for every downstream call.
Timeouts are set per-request by each service client because latencies differ by an order of
magnitude (a RAG ingest or a deep MAKER decomposition can run minutes).
"""

from __future__ import annotations

import httpx

from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import TenantContext

_client: httpx.AsyncClient | None = None


def init_client() -> None:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.http_connect_timeout)
        )


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def client() -> httpx.AsyncClient:
    if _client is None:
        raise UpstreamError("orchestrator", "HTTP client not initialised")
    return _client


def identity_headers(ctx: TenantContext) -> dict[str, str]:
    """Full identity set required by rag-svc and council-svc."""
    return {
        "X-Company-Id": ctx.company_id,
        "X-User-Id": ctx.user_id,
        "X-User-Role": ctx.user_role,
        "X-Correlation-Id": ctx.correlation_id,
    }


def tenant_headers(ctx: TenantContext) -> dict[str, str]:
    """Minimal set required by maker-svc (company + correlation only)."""
    return {
        "X-Company-Id": ctx.company_id,
        "X-Correlation-Id": ctx.correlation_id,
    }
