"""Bounded decimal arithmetic; never evaluate generated code."""
from decimal import Decimal

from cot_research.models import ToolArguments

TOOL_SPEC = [{"type": "function", "function": {
    "name": "calculate", "description": "Exact decimal sum or first value minus all remaining values.",
    "parameters": {"type": "object", "properties": {
        "operation": {"type": "string", "enum": ["sum", "subtract"]},
        "values": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 40}},
        "required": ["operation", "values"], "additionalProperties": False}}}]


def calculate(arguments: dict) -> str:
    args = ToolArguments.model_validate(arguments)
    if any(not x.is_finite() or abs(x) > Decimal("1e18") for x in args.values):
        raise ValueError("Only finite financial values within the tool limit are accepted.")
    if args.operation == "sum":
        return str(sum(args.values, Decimal(0)))
    return str(args.values[0] - sum(args.values[1:], Decimal(0)))


def reconcile(net_income: Decimal, adjustments: list[Decimal], cash_flow: Decimal) -> Decimal:
    return cash_flow - net_income - sum(adjustments, Decimal(0))
