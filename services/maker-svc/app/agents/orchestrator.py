"""MAKER orchestrator — drives the recursive fan-out and assembles the Venture Graph.

Strategy: expand one tier at a time, but fan out across ALL parents at that tier in parallel via a
bounded thread pool. So every Major is decomposed into Mediums concurrently, then every Medium into
Minis concurrently, etc. Each expansion optionally runs the validator (critic) pass.

Sync by design: Strands Agent calls are blocking; we parallelize with threads and the router runs
this in a threadpool (`run_in_threadpool`) so the FastAPI event loop stays free.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from ..config import settings
from ..core.errors import DecompositionError
from ..models.schemas import (
    ChildDraft,
    DecomposeRequest,
    GraphStats,
    Node,
    TIER_OWNER,
    TIER_ORDER,
    Tier,
    VentureGraph,
)
from . import decomposer, knowledge

log = logging.getLogger("maker.orchestrator")

# child tier for a given parent tier
_NEXT: dict[Tier, Tier] = {Tier.major: Tier.medium, Tier.medium: Tier.mini, Tier.mini: Tier.nano}


def _caps(req: DecomposeRequest) -> dict[Tier, int]:
    c = req.config
    return {
        Tier.major: c.max_major or settings.max_major,
        Tier.medium: c.max_medium_per_major or settings.max_medium_per_major,
        Tier.mini: c.max_mini_per_medium or settings.max_mini_per_medium,
        Tier.nano: c.max_nano_per_mini or settings.max_nano_per_mini,
    }


def _company_ctx(req: DecomposeRequest) -> str:
    c = req.company
    lines = [f"Company: {c.name}", f"What it does: {c.description}"]
    if c.industry:
        lines.append(f"Industry: {c.industry}")
    if c.stage:
        lines.append(f"Stage: {c.stage}")
    if c.goals:
        lines.append("Founder goals:\n" + "\n".join(f"  - {g}" for g in c.goals))
    if req.pitch_deck_text:
        deck = req.pitch_deck_text.strip()
        deck = deck[:8000] + (" …[truncated]" if len(deck) > 8000 else "")
        lines.append(f"\nPITCH DECK (extracted):\n{deck}")
    return "\n".join(lines)


def _draft_to_node(draft: ChildDraft, node_id: str, tier: Tier) -> Node:
    return Node(
        id=node_id,
        tier=tier,
        owner=TIER_OWNER[tier],
        title=draft.title,
        description=draft.description,
        success_criteria=draft.success_criteria,
        rvi=draft.rvi,
        est_hours=draft.est_hours,
        risk=draft.risk,
        red_rectangle=draft.red_rectangle,
        red_rectangle_reason=draft.red_rectangle_reason,
        blockbuster_alignment=draft.blockbuster_alignment,
        dependencies=draft.dependencies_hint,
    )


def _apply_validation(company_ctx: str, parent_line: str | None, tier: Tier, drafts: list[ChildDraft]) -> list[ChildDraft]:
    """Keep the validator's approved subset; mark its escalations Red Rectangle. Fail-open on error."""
    try:
        verdict = decomposer.validate(company_ctx, parent_line, tier, drafts)
    except Exception as e:  # noqa: BLE001 — never let the critic sink the decomposition
        log.warning("validator failed; keeping all drafts", extra={"tier": tier.value, "detail": str(e)})
        return drafts
    approved = set(verdict.approved_titles)
    escalate = set(verdict.escalate_titles)
    kept = [d for d in drafts if d.title in approved] if approved else drafts
    if not kept:  # validator rejected everything — distrust it, keep originals
        kept = drafts
    for d in kept:
        if d.title in escalate:
            d.red_rectangle = True
            d.red_rectangle_reason = d.red_rectangle_reason or "Flagged human-only by MAKER validator."
    return kept


def _expand_one(company_ctx: str, parent: Node, child_tier: Tier, cap: int, do_validate: bool) -> list[Node]:
    parent_line = f"{parent.title} — {parent.description}"
    drafts = decomposer.decompose(company_ctx, parent_line, child_tier, cap)
    if do_validate and drafts:
        drafts = _apply_validation(company_ctx, parent_line, child_tier, drafts)
    children = [_draft_to_node(d, f"{parent.id}.{i}", child_tier) for i, d in enumerate(drafts, 1)]
    parent.children = children
    return children


def build_graph(req: DecomposeRequest, correlation_id: str) -> VentureGraph:
    caps = _caps(req)
    company_ctx = _company_ctx(req)
    do_validate = req.config.validate_tiers
    target_depth_idx = TIER_ORDER.index(req.config.depth)

    # ---- Tier 1: Majors (root expansion) ----
    major_drafts = decomposer.decompose(company_ctx, None, Tier.major, caps[Tier.major])
    if do_validate and major_drafts:
        major_drafts = _apply_validation(company_ctx, None, Tier.major, major_drafts)
    if not major_drafts:
        raise DecompositionError("agent produced no Major milestones")
    majors = [_draft_to_node(d, str(i), Tier.major) for i, d in enumerate(major_drafts, 1)]
    log.info("majors generated", extra={"correlation_id": correlation_id, "tier": "major", "count": len(majors)})

    # ---- Tiers 2..4: fan out across ALL parents at each level, in parallel ----
    generated = [Tier.major]
    frontier = majors
    for tier in (Tier.medium, Tier.mini, Tier.nano):
        if TIER_ORDER.index(tier) > target_depth_idx or not frontier:
            break
        cap = caps[tier]
        with ThreadPoolExecutor(max_workers=settings.max_workers) as pool:
            results = list(pool.map(
                lambda p: _expand_one(company_ctx, p, tier, cap, do_validate), frontier
            ))
        frontier = [child for group in results for child in group]
        generated.append(tier)
        log.info("tier generated", extra={"correlation_id": correlation_id, "tier": tier.value, "count": len(frontier)})

    stats = _stats(majors, generated)
    return VentureGraph(
        company=req.company.name,
        correlation_id=correlation_id,
        generated_tiers=generated,
        nodes=majors,
        stats=stats,
        knowledge_sources=knowledge.source_labels(),
        notes=_notes(stats),
    )


def _walk(nodes: list[Node]):
    for n in nodes:
        yield n
        yield from _walk(n.children)


def _stats(majors: list[Node], generated: list[Tier]) -> GraphStats:
    counts = {t.value: 0 for t in TIER_ORDER}
    total_hours = 0.0
    rr = 0
    for n in _walk(majors):
        counts[n.tier.value] += 1
        # Bottom-up effort: only count leaves so parent estimates don't double-count their children.
        if not n.children:
            total_hours += n.est_hours
        if n.red_rectangle:
            rr += 1
    total = sum(counts.values())
    return GraphStats(
        counts=counts,
        total_nodes=total,
        total_est_hours=round(total_hours, 1),
        red_rectangle_count=rr,
        deepest_tier=generated[-1],
    )


def _notes(stats: GraphStats) -> list[str]:
    notes = [
        "Decomposition grounded in Blockbusters (decision guardrail) + The Entrepreneur's Manual (playbook).",
        "Validator pass stands in for full K-threshold voting in this basic version.",
    ]
    if stats.red_rectangle_count:
        notes.append(
            f"{stats.red_rectangle_count} node(s) flagged RED RECTANGLE — human-only decisions requiring "
            "Operator confirmation before execution."
        )
    return notes
