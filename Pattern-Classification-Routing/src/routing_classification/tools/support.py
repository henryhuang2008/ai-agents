"""Read-only mock support-policy tool."""

from copy import deepcopy
from typing import Literal

from langchain_core.tools import tool

from routing_classification.core.schemas import Contract
from routing_classification.tools.mock_data import POLICIES


class PolicyArguments(Contract):
    topic: Literal["returns", "shipping", "warranty"]


@tool(args_schema=PolicyArguments)
def get_support_policy(topic: str) -> dict:
    """Read one synthetic policy: returns, shipping, or warranty. Does not perform actions."""
    return {"status": "ok", "data": deepcopy(POLICIES[topic])}
