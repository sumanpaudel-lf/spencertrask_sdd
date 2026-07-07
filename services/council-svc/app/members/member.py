import json
import re

from ..adapters import bedrock
from ..config import settings
from ..models.schemas import Ballot

_SYSTEM = (
    "You are a member of an ST3 decision council. You will be given a proposal. Evaluate it "
    "critically and independently. Respond with ONLY a JSON object (no prose, no code fences) of "
    'the form: {"vote": "approve" | "reject", "confidence": <0..1>, "reasoning": "<1-2 sentences>"}. '
    "If you reject, your reasoning MUST state the concrete objection (anti-sycophancy)."
)


def _parse(raw: str) -> tuple[str, float, str]:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            d = json.loads(m.group(0))
            vote = "approve" if str(d.get("vote", "")).lower().startswith("approve") else "reject"
            conf = float(d.get("confidence", 0.5))
            return vote, max(0.0, min(1.0, conf)), str(d.get("reasoning", "")).strip()
        except Exception:  # noqa: BLE001
            pass
    # Fallback: infer from text
    vote = "approve" if "approve" in raw.lower() else "reject"
    return vote, 0.5, raw[:200].strip()


class BedrockMember:
    def __init__(self, cfg: dict) -> None:
        self.member_id = cfg["member_id"]
        self.vendor = cfg["vendor"]
        self.model = cfg["model"]
        self.display = cfg["display"]
        self.effort = cfg.get("effort")

    async def cast(self, proposal_text: str, grounding: list[str]) -> Ballot:
        ctx = ("\n\nRelevant context:\n" + "\n".join(grounding)) if grounding else ""
        user = f"Proposal to evaluate:\n{proposal_text}{ctx}"
        raw = await bedrock.converse(self.model, _SYSTEM, user, settings.member_max_tokens, self.effort)
        vote, conf, reasoning = _parse(raw)
        return Ballot(
            member_id=self.member_id, vendor=self.vendor, model=self.model, display=self.display,
            vote=vote, confidence=round(conf, 3), reasoning=reasoning, effort=self.effort,
        )
