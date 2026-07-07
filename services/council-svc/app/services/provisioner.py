from ..config import settings
from ..core.errors import DiversityError
from ..members.member import BedrockMember
from ..members.roster import JUDGE, roster_for


def _assert_diverse(cfgs: list[dict]) -> None:
    if len(cfgs) < settings.min_members:
        raise DiversityError(f"roster has {len(cfgs)} members; need >= {settings.min_members}")
    if len({c["vendor"] for c in cfgs}) < settings.min_vendors:
        raise DiversityError(f"roster spans <{settings.min_vendors} vendors")


def resolve(company_id: str) -> list[BedrockMember]:
    cfgs = roster_for(company_id)
    _assert_diverse(cfgs)
    return [BedrockMember(c) for c in cfgs]


def roster_view(company_id: str) -> tuple[list[dict], dict, int, bool]:
    cfgs = roster_for(company_id)
    vendors = {c["vendor"] for c in cfgs}
    diverse = len(cfgs) >= settings.min_members and len(vendors) >= settings.min_vendors
    return cfgs, JUDGE, len(vendors), diverse
