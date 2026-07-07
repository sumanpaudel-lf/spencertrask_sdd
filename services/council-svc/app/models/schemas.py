from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["CompanyAdmin", "Executive", "TeamLead", "Contributor"]
DecisionClass = Literal["decomposition", "nano_outcome", "decision", "publish_gate"]
Reversibility = Literal["type_1", "type_2"]
Outcome = Literal["ratified", "escalated", "rejected"]
Vote = Literal["approve", "reject", "abstain"]


class TenantContext(BaseModel):
    company_id: str
    user_id: str
    user_role: Role
    correlation_id: str


class Ballot(BaseModel):
    member_id: str
    vendor: str
    model: str
    display: str
    vote: Vote
    confidence: float
    reasoning: str
    effort: str | None = None


class Dissent(BaseModel):
    member_id: str
    counter_reasoning: str


class ConsensusTally(BaseModel):
    k: int
    n: int
    agree: int


class JudgeVerdict(BaseModel):
    model: str
    display: str
    outcome: Outcome
    rationale: str


class VoteRequest(BaseModel):
    proposal_id: str
    decision_class: DecisionClass = "decision"
    reversibility: Reversibility = "type_2"
    k_threshold: int | None = None
    proposal: str  # free-text statement of the proposal to evaluate
    grounding: list[str] = Field(default_factory=list)


class CouncilDecision(BaseModel):
    proposal_id: str
    outcome: Outcome
    consensus: ConsensusTally
    ballots: list[Ballot]
    dissent: list[Dissent]
    judge: JudgeVerdict
    decision_report_id: str
    correlation_id: str
    escalation_reason: str | None = None


class RosterMemberView(BaseModel):
    member_id: str
    vendor: str
    model: str
    display: str


class RosterView(BaseModel):
    company_id: str
    members: list[RosterMemberView]
    judge: RosterMemberView
    vendor_count: int
    diverse: bool
