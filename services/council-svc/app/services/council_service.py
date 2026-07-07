import asyncio
import json
import logging
import re
import uuid

from ..adapters import bedrock
from ..adapters.decision_store import store
from ..config import settings
from ..members.roster import JUDGE
from ..models.schemas import (
    Ballot,
    ConsensusTally,
    CouncilDecision,
    JudgeVerdict,
    TenantContext,
    VoteRequest,
)
from . import aggregator, provisioner

log = logging.getLogger("council-svc.service")

_JUDGE_SYSTEM = (
    "You are the presiding judge of an ST3 decision council (Claude Opus 4.6). You are given a "
    "proposal and the independent ballots of the council members (their votes, confidence, and "
    "reasoning). Weigh the evidence and dissent — do not merely count votes. Decide the outcome. "
    'Respond with ONLY a JSON object: {"outcome": "ratified" | "escalated" | "rejected", '
    '"rationale": "<2-3 sentences explaining the decision, referencing member reasoning>"}. '
    "Use 'escalated' when the council is genuinely split or the decision needs human judgment; "
    "'rejected' when a member surfaced a decisive, unrebutted flaw; 'ratified' when there is sound "
    "majority support without a blocking objection."
)


def _extract_json(raw: str) -> dict:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:  # noqa: BLE001
            return {}
    return {}


async def _judge(proposal: str, ballots: list[Ballot], tally: ConsensusTally) -> JudgeVerdict:
    lines = [f"- {b.display} [{b.vendor}]: {b.vote.upper()} (conf {b.confidence}) — {b.reasoning}" for b in ballots]
    user = (
        f"Proposal:\n{proposal}\n\n"
        f"Council ballots ({tally.agree}/{tally.n} approve, threshold K={tally.k}):\n"
        + "\n".join(lines)
        + "\n\nDeliver your verdict as JSON."
    )
    raw = await bedrock.converse(settings.judge_model, _JUDGE_SYSTEM, user, settings.judge_max_tokens)
    d = _extract_json(raw)
    outcome = d.get("outcome", "escalated")
    if outcome not in ("ratified", "escalated", "rejected"):
        outcome = "escalated"
    return JudgeVerdict(model=settings.judge_model, display=JUDGE["display"],
                        outcome=outcome, rationale=str(d.get("rationale", raw[:300])).strip())


async def vote(ctx: TenantContext, req: VoteRequest) -> CouncilDecision:
    existing = await store.get(ctx.company_id, req.proposal_id)  # idempotency
    if existing is not None:
        return CouncilDecision(**existing)

    members = provisioner.resolve(ctx.company_id)  # raises DiversityError (503) if non-diverse
    k = req.k_threshold or settings.k_default

    ballots = list(await asyncio.gather(*(m.cast(req.proposal, req.grounding) for m in members)))
    consensus, _reached = aggregator.tally(ballots, k)
    verdict = await _judge(req.proposal, ballots, consensus)

    escalation_reason: str | None = None
    if req.reversibility == "type_1":
        outcome = "escalated"
        escalation_reason = "type_1 irreversible — mandatory Red Rectangle (judge advisory only)"
    else:
        outcome = verdict.outcome
        if outcome == "escalated":
            escalation_reason = "judge escalated to human review"

    decision = CouncilDecision(
        proposal_id=req.proposal_id, outcome=outcome, consensus=consensus, ballots=ballots,
        dissent=aggregator.dissent_of(ballots), judge=verdict,
        decision_report_id=f"dr-{uuid.uuid4().hex[:12]}", correlation_id=ctx.correlation_id,
        escalation_reason=escalation_reason,
    )
    await store.put(ctx.company_id, req.proposal_id, decision.model_dump(mode="json"))
    log.info("council decided", extra={"company_id": ctx.company_id, "correlation_id": ctx.correlation_id,
                                       "proposal_id": req.proposal_id, "operation": "vote",
                                       "detail": {"outcome": outcome, "agree": consensus.agree, "n": consensus.n}})
    return decision


async def get_decision(company_id: str, proposal_id: str) -> CouncilDecision | None:
    d = await store.get(company_id, proposal_id)
    return CouncilDecision(**d) if d else None
