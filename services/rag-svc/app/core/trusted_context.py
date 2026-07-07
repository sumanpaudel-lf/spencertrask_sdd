import uuid

from fastapi import Header, HTTPException

from ..models.schemas import TenantContext

_VALID_ROLES = {"CompanyAdmin", "Executive", "TeamLead", "Contributor"}

# Privilege order, lowest → highest. A requester reads docs allowed to its role or any lower role.
_ORDER = ["Contributor", "TeamLead", "Executive", "CompanyAdmin"]


def effective_roles(role: str) -> list[str]:
    idx = _ORDER.index(role)
    return _ORDER[: idx + 1]


async def trusted_context(
    x_company_id: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_role: str | None = Header(default=None),
    x_correlation_id: str | None = Header(default=None),
) -> TenantContext:
    """Bind tenant/role/user from trusted headers ONLY (REQ-RAG-004). Missing → 400."""
    if not x_company_id or not x_user_id or not x_user_role:
        raise HTTPException(status_code=400, detail="missing required identity headers")
    if x_user_role not in _VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"invalid role '{x_user_role}'")
    return TenantContext(
        company_id=x_company_id,
        user_id=x_user_id,
        user_role=x_user_role,  # type: ignore[arg-type]
        correlation_id=x_correlation_id or str(uuid.uuid4()),
    )
