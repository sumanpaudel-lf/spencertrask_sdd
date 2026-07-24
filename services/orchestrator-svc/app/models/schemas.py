from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Role = Literal["CompanyAdmin", "Executive", "TeamLead", "Contributor"]
Reversibility = Literal["type_1", "type_2"]
StageStatus = Literal["ok", "skipped", "error"]


class TenantContext(BaseModel):
    company_id: str
    user_id: str
    user_role: Role
    correlation_id: str


# ---------------------------------------------------------------- request


class VentureInput(BaseModel):
    name: str = Field(description="Company / venture name.")
    description: str = Field(description="What the company does / the venture concept.")
    industry: str | None = None
    stage: str | None = Field(
        default=None, description="e.g. idea, pre-seed, seed, series-a"
    )
    goals: list[str] = Field(
        default_factory=list, description="Founder-stated objectives."
    )


class PipelineOptions(BaseModel):
    depth: Literal["major", "medium", "mini", "nano"] | None = Field(
        default=None,
        description="Deepest MAKER tier to generate. Defaults to service config.",
    )
    validate_tiers: bool = Field(
        default=True, description="Run MAKER's per-tier validator/critic."
    )
    grounding_query: str | None = Field(
        default=None,
        description="Question posed to rag-svc to build grounding. Defaults to service config.",
    )
    max_context_chunks: int = Field(default=5, ge=1, le=20)
    reversibility: Reversibility = Field(
        default="type_2",
        description="type_1 forces council escalation (Red Rectangle).",
    )
    k_threshold: int | None = Field(
        default=None, description="Council approval threshold override."
    )
    pitch_deck_asset_id: str | None = Field(
        default=None,
        description="Existing file-svc asset id to use instead of uploading a deck.",
    )
    pitch_deck_text: str | None = Field(
        default=None,
        description="Pre-extracted deck text; bypasses file+RAG grounding as MAKER input.",
    )


class PipelineRequest(BaseModel):
    """JSON body for POST /v1/pipeline/run. The deck itself is uploaded to file-svc by an upstream
    service; here we only receive its `pitch_deck_asset_id` (or pre-extracted `pitch_deck_text`)."""

    company: VentureInput
    options: PipelineOptions = Field(default_factory=PipelineOptions)


# ---------------------------------------------------------------- response


class PipelineStage(BaseModel):
    name: str
    status: StageStatus
    duration_ms: int
    summary: str
    detail: dict[str, Any] | None = Field(
        default=None,
        description="The raw (or trimmed) downstream response for this stage.",
    )
    error: str | None = None


class PipelineTrace(BaseModel):
    correlation_id: str
    company: str
    final_outcome: str = Field(
        description="Council outcome (ratified|escalated|rejected) or 'no_vote' if council was skipped."
    )
    stages: list[PipelineStage]
    grounding_used: bool
    venture_graph_stats: dict[str, Any] | None = None
    council_decision: dict[str, Any] | None = None
    total_ms: int
