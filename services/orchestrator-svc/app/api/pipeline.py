import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from ..core.tenant_context import tenant_context
from ..models.schemas import PipelineRequest, PipelineTrace, TenantContext
from ..services import pipeline

router = APIRouter(prefix="/v1/pipeline", tags=["pipeline"])
log = logging.getLogger("orchestrator.api")


@router.post("/run", response_model=PipelineTrace)
async def run_pipeline(
    req: PipelineRequest,
    ctx: Annotated[TenantContext, Depends(tenant_context)],
) -> PipelineTrace:
    """Run the full venture-planning pipeline end-to-end:
    **file-svc** (fetch the already-uploaded deck) → **rag-svc** (index + ground) →
    **maker-svc** (decompose) → **council-svc** (go/no-go vote), returning a stage-by-stage trace.

    The deck is uploaded to file-svc by an upstream service; pass its `options.pitch_deck_asset_id`
    here (or `options.pitch_deck_text` to skip retrieval), or omit both to ground on whatever is
    already indexed for the company."""
    log.info(
        "pipeline start",
        extra={
            "correlation_id": ctx.correlation_id,
            "company_id": ctx.company_id,
            "asset_id": req.options.pitch_deck_asset_id,
        },
    )
    return await pipeline.run(ctx, req.company, req.options)
