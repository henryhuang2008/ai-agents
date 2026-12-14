"""The product agent can only use the catalog tool."""

from routing_classification.agents.base import ToolAgent
from routing_classification.core.contracts import Model
from routing_classification.tools.products import get_product


class ProductAgent(ToolAgent):
    def __init__(self, model: Model, *, max_turns: int = 3, max_answer_chars: int = 20000) -> None:
        super().__init__(
            model,
            name="product_agent",
            intent="product_info",
            tool=get_product,
            instructions=(
                "Use get_product for the exact product. "
                "Explain its actual price, stock and features."
            ),
            max_turns=max_turns,
            max_answer_chars=max_answer_chars,
        )
