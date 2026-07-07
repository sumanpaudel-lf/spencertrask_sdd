from fastapi import APIRouter, Depends

from ..core.tenant_context import tenant_context
from ..models.schemas import CouncilDecision, TenantContext, VoteRequest
from ..services import council_service

router = APIRouter(prefix="/v1/council", tags=["vote"])


@router.post("/vote", response_model=CouncilDecision)
async def vote(req: VoteRequest, ctx: TenantContext = Depends(tenant_context)) -> CouncilDecision:
    return await council_service.vote(ctx, req)
