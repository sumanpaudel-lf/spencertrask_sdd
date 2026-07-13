import uuid

from fastapi import Header

from ..models.schemas import TenantContext


async def tenant_context(
    x_company_id: str | None = Header(default=None),
    x_correlation_id: str | None = Header(default=None),
) -> TenantContext:
    # maker-svc is invoked by the Planning System; company scoping is required, but role gating
    # happens upstream. Accept X-Company-Id (fall back to a body-provided id in the router if absent).
    return TenantContext(
        company_id=x_company_id or "anonymous",
        correlation_id=x_correlation_id or str(uuid.uuid4()),
    )
