from dataclasses import dataclass


@dataclass(frozen=True)
class ProposalDraft:
    priority: str
    reply_draft: str
    reason: str
    article_ids: list[str]


class ProposalError(ValueError):
    pass


class StaleProposalError(ValueError):
    pass
