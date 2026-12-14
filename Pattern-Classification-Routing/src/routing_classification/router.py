"""All agent routing is visible here as ordinary if/elif conditions."""

from routing_classification.agents.base import ToolAgent
from routing_classification.agents.order import OrderAgent
from routing_classification.agents.product import ProductAgent
from routing_classification.agents.support import SupportAgent
from routing_classification.core.config import Settings
from routing_classification.core.contracts import Model
from routing_classification.core.errors import WorkflowError
from routing_classification.core.schemas import Task


def route(task: Task, model: Model, settings: Settings) -> ToolAgent:
    if task.intent == "order_status":
        return OrderAgent(
            model, max_turns=settings.max_agent_turns, max_answer_chars=settings.max_answer_chars
        )
    elif task.intent == "product_info":
        return ProductAgent(
            model, max_turns=settings.max_agent_turns, max_answer_chars=settings.max_answer_chars
        )
    elif task.intent == "support_policy":
        return SupportAgent(
            model, max_turns=settings.max_agent_turns, max_answer_chars=settings.max_answer_chars
        )
    else:
        raise WorkflowError("unsupported_intent", "No agent is configured for this intent.")
