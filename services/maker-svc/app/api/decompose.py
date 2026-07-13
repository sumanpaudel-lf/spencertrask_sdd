import logging
import time
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool

from ..agents import agentcore_client
from ..agents.orchestrator import build_graph
from ..config import settings
from ..core.tenant_context import tenant_context
from ..models.schemas import DecomposeRequest, TenantContext, VentureGraph

router = APIRouter(prefix="/v1/maker", tags=["maker"])
log = logging.getLogger("maker.api")


@router.post("/decompose", response_model=VentureGraph)
async def decompose(
    req: DecomposeRequest,
    ctx: TenantContext = Depends(tenant_context),
    via: Literal["auto", "local", "agentcore"] = Query(
        default="auto",
        description="auto = use the configured default; local = decompose in-process; "
        "agentcore = proxy to the deployed AgentCore Runtime (shows up in the AgentCore console).",
    ),
) -> VentureGraph:
    """Recursively decompose a venture into a Major->Medium->Mini->Nano Venture Graph via the MAKER
    subagent swarm. Grounded in the Blockbusters + Entrepreneur's-Manual briefs.

    Routing: `via=agentcore` (or `USE_AGENTCORE=true`) delegates to the deployed **AgentCore
    Runtime** — the request flows through AgentCore, which then calls Bedrock. `via=local` runs the
    same orchestration in-process. `via=auto` follows the `use_agentcore` setting."""
    use_agentcore = via == "agentcore" or (via == "auto" and settings.use_agentcore)
    route = "agentcore" if use_agentcore else "local"
    started = time.monotonic()
    log.info("decompose start", extra={"correlation_id": ctx.correlation_id, "operation": "decompose",
                                       "company_id": ctx.company_id, "detail": f"via={route}"})

    if use_agentcore:
        payload = req.model_dump(mode="json") | {"correlation_id": ctx.correlation_id}
        data = await run_in_threadpool(agentcore_client.invoke_runtime, payload, ctx.correlation_id)
        graph = VentureGraph.model_validate(data)
    else:
        graph = await run_in_threadpool(build_graph, req, ctx.correlation_id)

    log.info("decompose done", extra={"correlation_id": ctx.correlation_id, "operation": "decompose",
                                      "company_id": ctx.company_id, "count": graph.stats.total_nodes,
                                      "duration_ms": round((time.monotonic() - started) * 1000),
                                      "detail": f"via={route}"})
    return graph
