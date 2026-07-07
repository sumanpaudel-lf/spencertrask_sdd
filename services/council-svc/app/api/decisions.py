from fastapi import APIRouter, Depends, HTTPException

from ..core.tenant_context import tenant_context
from ..models.schemas import CouncilDecision, RosterMemberView, RosterView, TenantContext
from ..services import council_service, provisioner

router = APIRouter(prefix="/v1/council", tags=["decisions"])


@router.get("/decisions/{proposal_id}", response_model=CouncilDecision)
async def get_decision(proposal_id: str, ctx: TenantContext = Depends(tenant_context)) -> CouncilDecision:
    decision = await council_service.get_decision(ctx.company_id, proposal_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="decision not found")
    return decision


@router.get("/roster", response_model=RosterView)
async def roster(ctx: TenantContext = Depends(tenant_context)) -> RosterView:
    cfgs, judge, vendor_count, diverse = provisioner.roster_view(ctx.company_id)
    return RosterView(
        company_id=ctx.company_id,
        members=[RosterMemberView(member_id=c["member_id"], vendor=c["vendor"], model=c["model"],
                                  display=c["display"]) for c in cfgs],
        judge=RosterMemberView(member_id=judge["member_id"], vendor=judge["vendor"],
                               model=judge["model"], display=judge["display"]),
        vendor_count=vendor_count, diverse=diverse,
    )
