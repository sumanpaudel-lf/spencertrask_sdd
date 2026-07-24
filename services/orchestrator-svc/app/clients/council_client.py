"""council-svc client — K-threshold consensus vote on the synthesized go/no-go proposal."""

from __future__ import annotations

import httpx

from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import TenantContext
from .http import client, identity_headers

_SVC = "council-svc"


async def vote(
    ctx: TenantContext,
    proposal_id: str,
    proposal: str,
    grounding: list[str],
    reversibility: str,
    k_threshold: int | None,
) -> dict:
    """Call POST /v1/council/vote. Returns a CouncilDecision dict."""
    url = f"{settings.council_svc_url}/v1/council/vote"
    body: dict = {
        "proposal_id": proposal_id,
        "decision_class": "decision",
        "reversibility": reversibility,
        "proposal": proposal,
        "grounding": grounding,
    }
    if k_threshold is not None:
        body["k_threshold"] = k_threshold
    try:
        resp = await client().post(
            url,
            headers=identity_headers(ctx),
            json=body,
            timeout=settings.council_timeout,
        )
    except httpx.HTTPError as e:
        raise UpstreamError(_SVC, f"vote request failed: {e}") from e
    if resp.status_code >= 400:
        raise UpstreamError(_SVC, f"vote {resp.status_code}: {resp.text[:300]}")
    return resp.json()
