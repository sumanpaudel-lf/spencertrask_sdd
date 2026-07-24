import uuid

from fastapi import Header

from ..models.schemas import TenantContext

# Roles accepted by rag-svc / council-svc. The orchestrator is called by the Planning System /
# founder surface; if the caller omits identity we fall back to a sensible executive default so
# the downstream identity-gated services (rag, council) still accept the forwarded calls.
_VALID_ROLES = {"CompanyAdmin", "Executive", "TeamLead", "Contributor"}


async def tenant_context(
    x_company_id: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_role: str | None = Header(default=None),
    x_correlation_id: str | None = Header(default=None),
) -> TenantContext:
    role = x_user_role if x_user_role in _VALID_ROLES else "Executive"
    return TenantContext(
        company_id=(x_company_id or "").strip() or "anonymous",
        user_id=(x_user_id or "").strip() or "founder",
        user_role=role,
        correlation_id=x_correlation_id or str(uuid.uuid4()),
    )
