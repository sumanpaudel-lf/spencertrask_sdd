from ..models.schemas import Ballot, ConsensusTally, Dissent


def tally(ballots: list[Ballot], k: int) -> tuple[ConsensusTally, bool]:
    agree = sum(1 for b in ballots if b.vote == "approve")
    return ConsensusTally(k=k, n=len(ballots), agree=agree), agree >= k


def dissent_of(ballots: list[Ballot]) -> list[Dissent]:
    return [Dissent(member_id=b.member_id, counter_reasoning=b.reasoning) for b in ballots if b.vote == "reject"]
