"""rag-svc client — indexes the deck and retrieves grounded context."""

from __future__ import annotations

import httpx

from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import TenantContext
from .http import client, identity_headers

_SVC = "rag-svc"


async def ingest_file(
    ctx: TenantContext, filename: str, data: bytes, title: str
) -> dict:
    """Parse (LiteParse) + chunk + embed (Titan) + index (Qdrant) the deck. Returns IngestResult."""
    url = f"{settings.rag_svc_url}/v1/contents/ingest-file"
    files = {"file": (filename, data, "application/pdf")}
    form = {"title": title}
    try:
        resp = await client().post(
            url,
            headers=identity_headers(ctx),
            files=files,
            data=form,
            timeout=settings.rag_ingest_timeout,
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"ingest request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"ingest {resp.status_code}: {resp.text[:300]}")
    return resp.json()


async def query(ctx: TenantContext, query_string: str, max_chunks: int) -> dict:
    """Retrieve scoped context and synthesize a grounded answer. Returns QueryResult."""
    url = f"{settings.rag_svc_url}/v1/contents/query"
    body = {
        "query_string": query_string,
        "search_parameters": {"max_context_chunks": max_chunks},
    }
    try:
        resp = await client().post(
            url,
            headers=identity_headers(ctx),
            json=body,
            timeout=settings.rag_query_timeout,
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"query request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"query {resp.status_code}: {resp.text[:300]}")
    return resp.json()
