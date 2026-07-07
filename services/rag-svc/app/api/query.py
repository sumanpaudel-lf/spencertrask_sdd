from fastapi import APIRouter, Depends

from ..core.trusted_context import trusted_context
from ..models.schemas import QueryRequest, QueryResult, TenantContext
from ..services import rag_service

router = APIRouter(prefix="/v1/contents", tags=["query"])


@router.post("/query", response_model=QueryResult)
async def query(req: QueryRequest, ctx: TenantContext = Depends(trusted_context)) -> QueryResult:
    """Retrieve scoped chunks and synthesize a grounded answer (Claude Haiku 4.5)."""
    return await rag_service.query(ctx, req)
