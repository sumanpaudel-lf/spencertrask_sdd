"""Pipeline orchestration — the cohesive chain the individual services never had.

Flow (each stage timed + fault-isolated):
    1. file-svc   — store the pitch deck, read it back (storage round-trip).
    2. rag-svc    — index the deck, then retrieve a grounded venture summary.
    3. maker-svc  — decompose the venture into a Major->Medium->Mini->Nano VentureGraph,
                    using the RAG summary as deck context.
    4. council-svc— vote on one synthesized go/no-go proposal, grounded in the RAG context.

A stage failure is recorded and downstream stages are skipped (not 500'd) so the demo always
returns a readable trace. We never log deck bytes, proposals or grounding text — ids/counts only.
"""

from __future__ import annotations

import logging
import time
import uuid

from ..clients import council_client, file_client, maker_client, rag_client
from ..config import settings
from ..core.errors import UpstreamError
from ..models.schemas import (
    PipelineOptions,
    PipelineStage,
    PipelineTrace,
    TenantContext,
    VentureInput,
)

log = logging.getLogger("orchestrator.pipeline")


def _now() -> float:
    return time.monotonic()


def _ms(start: float) -> int:
    return round((_now() - start) * 1000)


def _majors(graph: dict) -> list[dict]:
    return [n for n in graph.get("nodes", []) if n.get("tier") == "major"]


def _synthesize_proposal(venture: VentureInput, graph: dict) -> str:
    """Build one aggregate go/no-go proposal from the venture + top of the MAKER graph."""
    stats = graph.get("stats", {})
    lines = [
        f"Venture: {venture.name} — {venture.description}",
        "",
        f"MAKER produced a plan of {stats.get('total_nodes', 0)} nodes across tiers "
        f"{', '.join(graph.get('generated_tiers', []))}, an estimated "
        f"{stats.get('total_est_hours', 0)} person-hours, with "
        f"{stats.get('red_rectangle_count', 0)} human-only (Red Rectangle) decision(s).",
        "",
        "Top Major milestones:",
    ]
    for m in _majors(graph):
        lines.append(
            f"  - {m.get('title')} (RVI {m.get('rvi')}) — {m.get('description')}"
        )
    lines.append("")
    lines.append(
        "Decision: Should the council ratify proceeding with this venture plan as the strategic "
        "go/no-go, given the grounding context provided?"
    )
    return "\n".join(lines)


async def run(
    ctx: TenantContext,
    venture: VentureInput,
    opts: PipelineOptions,
) -> PipelineTrace:
    t0 = _now()
    stages: list[PipelineStage] = []
    grounding: list[str] = []
    pitch_text = opts.pitch_deck_text
    graph: dict | None = None
    decision: dict | None = None

    # ---- Stage 1: file-svc (fetch the already-uploaded deck) -------------------------------
    # The deck is uploaded to file-svc by an upstream service; the orchestrator receives its
    # asset id in the request body and pulls the bytes here to hand to RAG for indexing.
    deck_bytes: bytes | None = None
    deck_name = "pitch_deck.pdf"
    if opts.pitch_deck_asset_id:
        s = _now()
        try:
            deck_bytes = await file_client.download(ctx, opts.pitch_deck_asset_id)
            deck_name = f"{opts.pitch_deck_asset_id}.pdf"
            stages.append(
                PipelineStage(
                    name="file-svc",
                    status="ok",
                    duration_ms=_ms(s),
                    summary=f"fetched asset {opts.pitch_deck_asset_id} ({len(deck_bytes)} bytes)",
                    detail={"asset_id": opts.pitch_deck_asset_id, "bytes": len(deck_bytes)},
                )
            )
        except UpstreamError as e:
            stages.append(
                PipelineStage(
                    name="file-svc",
                    status="error",
                    duration_ms=_ms(s),
                    summary="asset fetch failed",
                    error=e.detail,
                )
            )
    else:
        reason = (
            "using provided pitch_deck_text"
            if opts.pitch_deck_text
            else "no deck asset; grounding uses whatever is already indexed"
        )
        stages.append(
            PipelineStage(
                name="file-svc",
                status="skipped",
                duration_ms=0,
                summary=reason,
            )
        )

    # ---- Stage 2: rag-svc (index deck + retrieve grounding) --------------------------------
    # 2a. ingest the deck if we have bytes
    if deck_bytes:
        s = _now()
        try:
            ingest = await rag_client.ingest_file(
                ctx, deck_name, deck_bytes, venture.name
            )
            stages.append(
                PipelineStage(
                    name="rag-svc:ingest",
                    status="ok",
                    duration_ms=_ms(s),
                    summary=f"indexed {ingest.get('chunks_indexed', 0)} chunks "
                    f"({ingest.get('naive_chunks', 0)} naive / {ingest.get('semantic_chunks', 0)} semantic)",
                    detail=ingest,
                )
            )
        except UpstreamError as e:
            stages.append(
                PipelineStage(
                    name="rag-svc:ingest",
                    status="error",
                    duration_ms=_ms(s),
                    summary="deck indexing failed",
                    error=e.detail,
                )
            )

    # 2b. retrieve grounded summary
    s = _now()
    q = opts.grounding_query or settings.default_grounding_query
    try:
        rag = await rag_client.query(ctx, q, opts.max_context_chunks)
        answer = rag.get("answer", "")
        chunks = rag.get("chunks", [])
        if answer:
            grounding.append(answer)
        grounding.extend(
            c.get("text_content", "") for c in chunks[: settings.grounding_chunk_count]
        )
        pitch_text = pitch_text or answer or None
        stages.append(
            PipelineStage(
                name="rag-svc:query",
                status="ok",
                duration_ms=_ms(s),
                summary=f"grounded on {rag.get('num_chunks', 0)} chunks via {rag.get('answer_model', '?')}",
                detail={
                    "query": q,
                    "answer": answer,
                    "chunks": [
                        {
                            "score": c.get("similarity_score"),
                            "strategy": c.get("chunk_strategy"),
                            "source": c.get("source_title"),
                        }
                        for c in chunks
                    ],
                },
            )
        )
    except UpstreamError as e:
        stages.append(
            PipelineStage(
                name="rag-svc:query",
                status="error",
                duration_ms=_ms(s),
                summary="grounding retrieval failed",
                error=e.detail,
            )
        )

    # ---- Stage 3: maker-svc (decompose) ----------------------------------------------------
    s = _now()
    depth = opts.depth or settings.default_depth
    try:
        graph = await maker_client.decompose(
            ctx, venture, pitch_text, depth, opts.validate_tiers
        )
        stats = graph.get("stats", {})
        stages.append(
            PipelineStage(
                name="maker-svc",
                status="ok",
                duration_ms=_ms(s),
                summary=f"{stats.get('total_nodes', 0)} nodes, ~{stats.get('total_est_hours', 0)}h, "
                f"{stats.get('red_rectangle_count', 0)} Red Rectangle; deepest={stats.get('deepest_tier')}",
                detail=graph,
            )
        )
    except UpstreamError as e:
        stages.append(
            PipelineStage(
                name="maker-svc",
                status="error",
                duration_ms=_ms(s),
                summary="decomposition failed",
                error=e.detail,
            )
        )

    # ---- Stage 4: council-svc (vote) -------------------------------------------------------
    if graph is None:
        stages.append(
            PipelineStage(
                name="council-svc",
                status="skipped",
                duration_ms=0,
                summary="no plan to vote on (MAKER did not produce a graph)",
            )
        )
        final_outcome = "no_vote"
    else:
        s = _now()
        proposal = _synthesize_proposal(venture, graph)
        proposal_id = f"pipeline-{ctx.correlation_id}-{uuid.uuid4().hex[:8]}"
        try:
            decision = await council_client.vote(
                ctx,
                proposal_id,
                proposal,
                grounding,
                opts.reversibility,
                opts.k_threshold,
            )
            consensus = decision.get("consensus", {})
            judge = decision.get("judge", {})
            stages.append(
                PipelineStage(
                    name="council-svc",
                    status="ok",
                    duration_ms=_ms(s),
                    summary=f"{decision.get('outcome', '?').upper()} "
                    f"({consensus.get('agree', 0)}/{consensus.get('n', 0)} approve, K={consensus.get('k', 0)}); "
                    f"judge={judge.get('display', '?')}",
                    detail=decision,
                )
            )
            final_outcome = decision.get("outcome", "no_vote")
        except UpstreamError as e:
            stages.append(
                PipelineStage(
                    name="council-svc",
                    status="error",
                    duration_ms=_ms(s),
                    summary="vote failed",
                    error=e.detail,
                )
            )
            final_outcome = "no_vote"

    log.info(
        "pipeline complete",
        extra={
            "correlation_id": ctx.correlation_id,
            "company_id": ctx.company_id,
            "outcome": final_outcome,
            "duration_ms": _ms(t0),
        },
    )

    return PipelineTrace(
        correlation_id=ctx.correlation_id,
        company=venture.name,
        final_outcome=final_outcome,
        stages=stages,
        grounding_used=bool(grounding),
        venture_graph_stats=(graph or {}).get("stats") if graph else None,
        council_decision=decision,
        total_ms=_ms(t0),
    )
