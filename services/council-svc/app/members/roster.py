"""Council roster — real Bedrock models across vendors. The judge (Opus 4.6) is separate."""

DEFAULT_ROSTER = [
    {"member_id": "m-nova", "vendor": "amazon", "model": "us.amazon.nova-pro-v1:0",
     "display": "Amazon Nova Pro", "effort": None},
    {"member_id": "m-haiku", "vendor": "anthropic", "model": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
     "display": "Claude Haiku 4.5", "effort": None},
    {"member_id": "m-sonnet", "vendor": "anthropic", "model": "us.anthropic.claude-sonnet-4-6",
     "display": "Claude Sonnet 4.6", "effort": "low"},
]

JUDGE = {"member_id": "m-opus-judge", "vendor": "anthropic",
         "model": "us.anthropic.claude-opus-4-6-v1", "display": "Claude Opus 4.6 (judge)"}


def roster_for(company_id: str) -> list[dict]:
    return list(DEFAULT_ROSTER)
