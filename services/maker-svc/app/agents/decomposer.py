"""Tier decomposer + validator subagents (Strands + Bedrock structured output).

Each call spins a fresh Strands Agent (cheap — wraps a shared, thread-safe BedrockModel) so
sibling branches can run in parallel without sharing conversation state.
"""

from __future__ import annotations

import warnings

from strands import Agent

from ..models.schemas import (
    ChildDraft,
    Decomposition,
    Tier,
    ValidatorVerdict,
)
from . import knowledge, llm

# Strands 1.46 warns that Agent.structured_output is deprecated; the replacement API is unstable
# across minor versions, so we pin to this call and silence the notice.
warnings.filterwarnings("ignore", message=".*structured_output.*", category=DeprecationWarning)

_MAKER_RULES = """You are a decomposition agent in ST3's MAKER engine (Maximal Agentic decomposition,
K-threshold voting, Red Rectangle escalation). You recursively break a venture into a milestone
taxonomy: Major(X.0) -> Medium(X.X) -> Mini(X.X.X) -> Nano(X.X.X.X).

Every node you emit MUST have:
- a specific, imperative title (no numbering — the engine assigns dotted ids),
- 2-4 concrete, measurable success_criteria,
- an rvi (Relative Value Index 0-100: strategic value, not effort),
- est_hours (person-hours) and a risk of low|medium|high,
- dependencies_hint: titles of SIBLING nodes it depends on (only among the ones you emit).

Ground every decision in the two reference briefs below. When a node advances a specific
Blockbuster pillar or Entrepreneur's-Manual principle, name it in blockbuster_alignment.

RED RECTANGLE (set red_rectangle=true + a reason) for any node that is a HUMAN-ONLY decision:
irreversible (Type-1) choices, legal/regulatory/IP/compliance, business-model or product pivots,
hiring/firing/comp for key people, go/no-go on funding or major capital, or anything that would
score a Blockbuster pillar below threshold. When unsure, escalate."""

_TIER_PERSONA: dict[Tier, str] = {
    Tier.major: (
        "TIER = MAJOR (X.0). Emit STRATEGIC OUTCOMES aligned to the company's lifecycle phase and the "
        "7-module venture model. Owner: Founder/Board. These are the 1-3 things that must be true for "
        "the venture to win this phase. Broad, outcome-level — not tasks."
    ),
    Tier.medium: (
        "TIER = MEDIUM (X.X). Given a Major milestone, emit TACTICAL DELIVERABLES a department lead owns. "
        "Each is a coherent workstream that materially advances the parent Major."
    ),
    Tier.mini: (
        "TIER = MINI (X.X.X). Given a Medium deliverable, emit EXECUTABLE WORK PACKAGES a contributor "
        "(plus their Digital Twin) can pick up and finish. Concrete, scoped, assignable."
    ),
    Tier.nano: (
        "TIER = NANO (X.X.X.X). Given a Mini work package, emit ATOMIC, smallest-verifiable ACTIONS. Each "
        "is a single unit of work with an unambiguous done-state, executed by the agent swarm and gated by "
        "MAKER K-threshold consensus before commit."
    ),
}


def _system_prompt(tier: Tier) -> str:
    return f"{_MAKER_RULES}\n\n{_TIER_PERSONA[tier]}\n\n{knowledge.briefs_block()}"


def _model_for(tier: Tier):
    return llm.major_model() if tier == Tier.major else llm.worker_model()


def decompose(company_ctx: str, parent_line: str | None, tier: Tier, cap: int) -> list[ChildDraft]:
    """Produce up to `cap` child drafts at `tier`. parent_line is None for the Major tier (root)."""
    agent = Agent(model=_model_for(tier), system_prompt=_system_prompt(tier), callback_handler=None)
    if parent_line is None:
        task = (
            f"VENTURE CONTEXT:\n{company_ctx}\n\n"
            f"Produce {cap} Major milestones for this venture. Return exactly {cap} unless fewer are "
            f"genuinely warranted."
        )
    else:
        task = (
            f"VENTURE CONTEXT:\n{company_ctx}\n\n"
            f"PARENT ({tier_parent_label(tier)}):\n{parent_line}\n\n"
            f"Decompose this parent into at most {cap} {tier.value} nodes. Fewer is fine if that is "
            f"genuinely complete; never pad."
        )
    result = agent.structured_output(Decomposition, task)
    return result.children[:cap]


def validate(company_ctx: str, parent_line: str | None, tier: Tier, children: list[ChildDraft]) -> ValidatorVerdict:
    """Critic pass: keep/drop/escalate the proposed children. Fail-open — on error, keep all."""
    agent = Agent(model=llm.validator_model(), callback_handler=None, system_prompt=(
        "You are the MAKER validator (the lightweight critic that stands in for full K-threshold voting). "
        "Given a parent milestone and proposed children, you: (1) drop redundant, off-strategy, or "
        "non-atomic children; (2) flag any child that is a human-only decision as escalate (Red Rectangle); "
        "(3) keep the rest. Be strict about strategy fit and non-overlap, but do not invent new nodes.\n\n"
        + knowledge.briefs_block()
    ))
    listing = "\n".join(
        f"- {c.title} :: rvi={c.rvi} hrs={c.est_hours} risk={c.risk.value}"
        f"{' [proposed-RR]' if c.red_rectangle else ''}"
        for c in children
    )
    parent_txt = parent_line or "(root — the venture itself)"
    task = (
        f"VENTURE CONTEXT:\n{company_ctx}\n\nPARENT:\n{parent_txt}\n\n"
        f"PROPOSED {tier.value.upper()} CHILDREN:\n{listing}\n\n"
        "Return approved_titles (subset to keep), rejected_titles, and escalate_titles. Titles MUST match "
        "the proposed titles verbatim."
    )
    return agent.structured_output(ValidatorVerdict, task)


def tier_parent_label(tier: Tier) -> str:
    return {Tier.medium: "MAJOR", Tier.mini: "MEDIUM", Tier.nano: "MINI"}.get(tier, "PARENT")
