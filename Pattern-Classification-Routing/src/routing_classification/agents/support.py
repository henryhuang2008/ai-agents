"""The support agent can only read a mock policy."""

from routing_classification.agents.base import ToolAgent
from routing_classification.core.contracts import Model
from routing_classification.tools.support import get_support_policy


class SupportAgent(ToolAgent):
    def __init__(self, model: Model, *, max_turns: int = 3, max_answer_chars: int = 20000) -> None:
        super().__init__(
            model,
            name="support_agent",
            intent="support_policy",
            tool=get_support_policy,
            instructions=(
                "Use get_support_policy for returns, shipping or warranty. "
                "Explain policy; never promise approvals."
            ),
            max_turns=max_turns,
            max_answer_chars=max_answer_chars,
        )
