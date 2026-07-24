"""maker-svc client — recursive venture decomposition into a VentureGraph."""

from __future__ import annotations

import httpx

from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import TenantContext, VentureInput
from .http import client, tenant_headers

_SVC = "maker-svc"


async def decompose(
    ctx: TenantContext,
    venture: VentureInput,
    pitch_deck_text: str | None,
    depth: str,
    validate_tiers: bool,
) -> dict:
    """Call POST /v1/maker/decompose. Returns a VentureGraph dict."""
    url = f"{settings.maker_svc_url}/v1/maker/decompose"
    body = {
        "company": {
            "name": venture.name,
            "description": venture.description,
            "industry": venture.industry,
            "stage": venture.stage,
            "goals": venture.goals,
        },
        "pitch_deck_text": pitch_deck_text,
        "config": {"depth": depth, "validate_tiers": validate_tiers},
    }
    try:
        resp = await client().post(
            url, headers=tenant_headers(ctx), json=body, timeout=settings.maker_timeout
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"decompose request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"decompose {resp.status_code}: {resp.text[:300]}")
    return resp.json()
