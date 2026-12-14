"""The order agent can only use the order tool."""

from routing_classification.agents.base import ToolAgent
from routing_classification.core.contracts import Model
from routing_classification.tools.orders import get_order


class OrderAgent(ToolAgent):
    def __init__(self, model: Model, *, max_turns: int = 3, max_answer_chars: int = 20000) -> None:
        super().__init__(
            model,
            name="order_agent",
            intent="order_status",
            tool=get_order,
            instructions=(
                "Look up the exact requested order. Explain status and tracking from get_order."
            ),
            max_turns=max_turns,
            max_answer_chars=max_answer_chars,
        )
