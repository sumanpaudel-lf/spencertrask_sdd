"""file-svc client — stores the pitch deck and reads it back (storage round-trip)."""

from __future__ import annotations

import httpx

from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import TenantContext
from .http import client

_SVC = "file-svc"


def _headers(ctx: TenantContext) -> dict[str, str]:
    # file-svc gates on X-Company-Id (or X-Tenant-Id) plus an optional static admin key.
    h = {"X-Company-Id": ctx.company_id, "X-Correlation-Id": ctx.correlation_id}
    if settings.file_admin_key:
        h["X-Admin-Key"] = settings.file_admin_key
    return h


async def upload(
    ctx: TenantContext, filename: str, data: bytes, mime: str, purpose: str = "reports"
) -> dict:
    """Upload the deck; returns the AssetRead dict (incl. asset_id)."""
    url = f"{settings.file_svc_url}/api/v1/files/upload"
    files = {"file": (filename, data, mime or "application/octet-stream")}
    form = {"purpose": purpose, "logical_name": filename}
    try:
        resp = await client().post(
            url,
            headers=_headers(ctx),
            files=files,
            data=form,
            timeout=settings.file_timeout,
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"upload request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"upload {resp.status_code}: {resp.text[:300]}")
    return resp.json()


async def download(ctx: TenantContext, asset_id: str) -> bytes:
    """Fetch the stored bytes back (proves the deck survives the storage round-trip)."""
    url = f"{settings.file_svc_url}/api/v1/files/{asset_id}/download"
    try:
        resp = await client().get(
            url, headers=_headers(ctx), timeout=settings.file_timeout
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"download request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"download {resp.status_code}: {resp.text[:300]}")
    return resp.content
