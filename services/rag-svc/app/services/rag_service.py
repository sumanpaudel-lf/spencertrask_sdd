import logging
import time
import uuid

from ..config import settings
from ..core.guardrails import sanitize
from ..core.trusted_context import effective_roles
from ..deps import answerer, embedder, parser, vector_store
from ..models.schemas import (
    IngestRequest,
    IngestResult,
    QueryRequest,
    QueryResult,
    RetrievedChunk,
    TenantContext,
)
from . import chunker

log = logging.getLogger("rag-svc.service")
_ALL_ROLES = ["Contributor", "TeamLead", "Executive", "CompanyAdmin"]


def _now_ms() -> int:
    return int(time.monotonic() * 1000)


async def _index(
    ctx: TenantContext, title: str, category: str, workspace_id: str,
    acl_roles: list[str], text: str,
) -> tuple[int, int, int]:
    """Chunk (naive + semantic), embed (Titan), upsert to Qdrant. Returns counts."""
    naive = chunker.naive_chunks(text)
    semantic = await chunker.semantic_chunks(text, embedder)
    tagged = [(c, "naive") for c in naive] + [(c, "semantic") for c in semantic]
    if not tagged:
        return 0, 0, 0

    vectors = await embedder.embed_many([c for c, _ in tagged])
    ts = int(time.time())
    for (chunk_text, strategy), vec in zip(tagged, vectors):
        await vector_store.upsert(
            point_id=str(uuid.uuid4()),
            vector=vec,
            payload={
                "company_id": ctx.company_id,
                "workspace_id": workspace_id,
                "document_category": category,
                "acl_roles": acl_roles,
                "chunk_strategy": strategy,
                "text_content": chunk_text,
                "source_title": title,
                "timestamp": ts,
            },
        )
    return len(tagged), len(naive), len(semantic)


async def ingest_text(ctx: TenantContext, req: IngestRequest) -> IngestResult:
    start = _now_ms()
    content = sanitize(req.payload.content)
    acl = list(req.metadata.acl_restricted_roles) or list(_ALL_ROLES)
    total, naive, semantic = await _index(
        ctx, req.payload.title, req.payload.document_category, req.metadata.workspace_id, acl, content
    )
    return IngestResult(
        correlation_id=ctx.correlation_id, source_title=req.payload.title,
        parser="text_block", embedding_model=embedder.name, chars_parsed=len(content),
        chunks_indexed=total, naive_chunks=naive, semantic_chunks=semantic, ingest_ms=_now_ms() - start,
    )


async def ingest_file(
    ctx: TenantContext, filename: str, data: bytes, title: str, category: str,
) -> IngestResult:
    """Parse a file with LiteParse, then chunk/embed/index."""
    start = _now_ms()
    text = await parser.parse(data, filename)
    text = sanitize(text)
    total, naive, semantic = await _index(
        ctx, title, category, "default", list(_ALL_ROLES), text
    )
    log.info("file ingested", extra={"company_id": ctx.company_id, "correlation_id": ctx.correlation_id,
                                     "operation": "ingest_file", "detail": {"chunks": total}})
    return IngestResult(
        correlation_id=ctx.correlation_id, source_title=title, parser=parser.name,
        embedding_model=embedder.name, chars_parsed=len(text), chunks_indexed=total,
        naive_chunks=naive, semantic_chunks=semantic, ingest_ms=_now_ms() - start,
    )


async def query(ctx: TenantContext, req: QueryRequest) -> QueryResult:
    t0 = _now_ms()
    qvec = await embedder.embed(req.query_string)
    points = await vector_store.search(
        ctx=ctx, vector=qvec,
        limit=req.search_parameters.max_context_chunks,
        score_threshold=req.search_parameters.similarity_threshold,
        effective_roles=effective_roles(ctx.user_role),
    )
    retrieval_ms = _now_ms() - t0

    chunks = [
        RetrievedChunk(
            chunk_id=str(p.id), similarity_score=round(float(p.score), 4),
            chunk_strategy=(p.payload or {}).get("chunk_strategy", ""),
            document_category=(p.payload or {}).get("document_category", ""),
            source_title=(p.payload or {}).get("source_title", ""),
            text_content=(p.payload or {}).get("text_content", ""),
        )
        for p in points
    ]

    t1 = _now_ms()
    answer, model = await answerer.answer(req.query_string, [c.text_content for c in chunks])
    answer_ms = _now_ms() - t1

    log.info("query answered", extra={"company_id": ctx.company_id, "correlation_id": ctx.correlation_id,
                                      "operation": "query", "records_retrieved_count": len(chunks)})
    return QueryResult(
        correlation_id=ctx.correlation_id, query=req.query_string, answer=answer,
        answer_model=model, embedding_model=embedder.name, num_chunks=len(chunks),
        retrieval_ms=retrieval_ms, answer_ms=answer_ms, chunks=chunks,
    )
