"""Wire + agent schemas for the MAKER engine.

Two families live here:
  * API contract  — DecomposeRequest / VentureGraph / Node (what callers see)
  * Agent I/O     — ChildDraft / Decomposition / ValidatorVerdict (what Strands structured-output
                    returns from each decomposer / validator call)

The MAKER taxonomy is Major(X.0) -> Medium(X.X) -> Mini(X.X.X) -> Nano(X.X.X.X). See
specs/component-architecture/maker/specs.md.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Tier(str, Enum):
    major = "major"
    medium = "medium"
    mini = "mini"
    nano = "nano"


TIER_ORDER: list[Tier] = [Tier.major, Tier.medium, Tier.mini, Tier.nano]

# Per §3.1 of the PRD: each tier has a canonical owner surface.
TIER_OWNER: dict[Tier, str] = {
    Tier.major: "Founder / Board",
    Tier.medium: "Team Lead",
    Tier.mini: "Contributor + Digital Twin",
    Tier.nano: "Agent swarm",
}


class Risk(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


# ---------------------------------------------------------------------------- API request

class Company(BaseModel):
    name: str
    description: str = Field(description="What the company does / the venture concept.")
    industry: str | None = None
    stage: str | None = Field(default=None, description="e.g. idea, pre-seed, seed, series-a")
    goals: list[str] = Field(default_factory=list, description="Founder-stated objectives, if any.")


class DecomposeConfig(BaseModel):
    depth: Tier = Field(default=Tier.nano, description="Deepest tier to generate.")
    max_major: int | None = None
    max_medium_per_major: int | None = None
    max_mini_per_medium: int | None = None
    max_nano_per_mini: int | None = None
    validate_tiers: bool = Field(default=True, description="Run the lightweight validator/critic pass per tier.")


class DecomposeRequest(BaseModel):
    company: Company
    pitch_deck_asset_id: str | None = Field(default=None, description="file-svc asset id of an uploaded deck.")
    pitch_deck_text: str | None = Field(default=None, description="Pre-extracted deck text (bypasses asset fetch).")
    config: DecomposeConfig = Field(default_factory=DecomposeConfig)


class TenantContext(BaseModel):
    company_id: str
    correlation_id: str


# ---------------------------------------------------------------------------- agent I/O

class ChildDraft(BaseModel):
    """One decomposed node as proposed by a tier decomposer (pre-id-assignment)."""

    title: str = Field(description="Imperative, specific outcome. No numbering.")
    description: str = Field(description="1-2 sentences on what this covers and why it matters.")
    success_criteria: list[str] = Field(description="2-4 concrete, measurable done-conditions.")
    rvi: float = Field(ge=0, le=100, description="Relative Value Index: strategic value 0-100.")
    est_hours: float = Field(ge=0, description="Estimated effort in person-hours.")
    risk: Risk = Risk.medium
    dependencies_hint: list[str] = Field(
        default_factory=list, description="Titles of sibling nodes this one depends on (best-effort)."
    )
    red_rectangle: bool = Field(
        default=False, description="True if this needs a human-only decision (Type-1/legal/hiring/pivot/funding)."
    )
    red_rectangle_reason: str | None = None
    blockbuster_alignment: str | None = Field(
        default=None, description="Which Blockbuster pillar / E-Manual principle this advances."
    )


class Decomposition(BaseModel):
    children: list[ChildDraft]


class ValidatorVerdict(BaseModel):
    """Critic pass over a parent's proposed children."""

    approved_titles: list[str] = Field(description="Titles to keep (subset of proposed).")
    rejected_titles: list[str] = Field(default_factory=list, description="Titles to drop (redundant/off-strategy).")
    escalate_titles: list[str] = Field(
        default_factory=list, description="Titles that must be flagged Red Rectangle (human-only)."
    )
    notes: str | None = None


# ---------------------------------------------------------------------------- API response

class Node(BaseModel):
    id: str = Field(description="Dotted MAKER id, e.g. '1', '1.2', '1.2.3', '1.2.3.4'.")
    tier: Tier
    owner: str
    title: str
    description: str
    success_criteria: list[str]
    rvi: float
    est_hours: float
    risk: Risk
    red_rectangle: bool = False
    red_rectangle_reason: str | None = None
    blockbuster_alignment: str | None = None
    dependencies: list[str] = Field(default_factory=list, description="Sibling titles this depends on.")
    children: list[Node] = Field(default_factory=list)


class GraphStats(BaseModel):
    counts: dict[str, int]
    total_nodes: int
    total_est_hours: float
    red_rectangle_count: int
    deepest_tier: Tier


class VentureGraph(BaseModel):
    company: str
    correlation_id: str
    generated_tiers: list[Tier]
    nodes: list[Node]
    stats: GraphStats
    knowledge_sources: list[str]
    notes: list[str] = Field(default_factory=list)


Node.model_rebuild()
