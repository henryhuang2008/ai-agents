"""Explicit tool allowlist; schemas validate text-parsed actions locally."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import JsonValue, ValidationError

from react_support.models.schemas import ContractModel
from react_support.services.orders import CustomerContext, OrderService
from react_support.services.repositories import FixtureRepositories
from react_support.tools.inventory import InventoryTools
from react_support.tools.orders import OrderTools
from react_support.tools.schemas import (
    CheckInventoryArguments,
    EstimateDeliveryArguments,
    GetOrderArguments,
    GetReturnPolicyArguments,
    ToolDescription,
    ToolError,
    ToolResult,
)

if TYPE_CHECKING:
    from react_support.rag.retrieval import PolicyRetriever


@dataclass(frozen=True)
class ToolDefinition[T: ContractModel]:
    name: str
    description: str
    arguments_model: type[T]
    handler: Callable[[T], ToolResult]
    read_only: bool = False


class ToolRegistry:
    def __init__(self, *, context: CustomerContext | None = None) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self._context = context

    @property
    def context(self) -> CustomerContext | None:
        return self._context

    def read_only_names(self) -> frozenset[str]:
        return frozenset(name for name, tool in self._tools.items() if tool.read_only)

    def register(self, definition: ToolDefinition) -> None:
        if not isinstance(definition.read_only, bool):
            raise ValueError("Read-only capability must be an explicit boolean.")
        if not isinstance(definition.name, str) or not re.fullmatch(
            r"[a-z][a-z0-9_]*", definition.name
        ):
            raise ValueError("Tool names must be lowercase identifiers.")
        if definition.name in self._tools:
            raise ValueError("A tool with that name is already registered.")
        if not isinstance(definition.description, str) or not definition.description.strip():
            raise ValueError("Tool descriptions must not be blank.")
        if not isinstance(definition.arguments_model, type) or not issubclass(
            definition.arguments_model, ContractModel
        ):
            raise ValueError("Tool arguments must use an application contract model.")
        if not callable(definition.handler):
            raise ValueError("Tool handlers must be callable.")
        self._tools[definition.name] = definition

    def describe(self) -> tuple[ToolDescription, ...]:
        """Metadata for the text prompt, never native API tool bindings."""
        return tuple(
            ToolDescription(
                name=tool.name,
                description=tool.description,
                arguments=tool.arguments_model.model_json_schema(),
            )
            for tool in self._tools.values()
        )

    def execute(self, name: str, arguments: dict[str, JsonValue]) -> ToolResult[JsonValue]:
        tool = self._tools.get(name) if isinstance(name, str) else None
        if tool is None:
            return ToolResult.failure(
                ToolError(code="unknown_tool", message="The requested tool is not registered.")
            )
        if not isinstance(arguments, dict):
            return self._invalid_arguments()
        try:
            parsed = tool.arguments_model.model_validate(arguments)
        except ValidationError:
            return self._invalid_arguments()
        try:
            result = tool.handler(parsed)
            if not isinstance(result, ToolResult):
                raise TypeError("A registered handler must return a tool envelope.")
            return ToolResult[JsonValue].model_validate(result.model_dump(mode="json"))
        except Exception:
            return ToolResult.failure(
                ToolError(code="internal_error", message="The tool could not complete the request.")
            )

    @staticmethod
    def _invalid_arguments() -> ToolResult[JsonValue]:
        return ToolResult.failure(
            ToolError(
                code="invalid_arguments",
                message="Arguments for this tool are invalid. Check its documented fields.",
            )
        )


def create_read_only_registry(
    repositories: FixtureRepositories,
    *,
    context: CustomerContext,
    policy_retriever: PolicyRetriever | None = None,
) -> ToolRegistry:
    """Create a registry per customer session; identity is not a model argument."""
    order_service = OrderService(repositories.orders, context=context)
    orders = OrderTools(order_service)
    inventory = InventoryTools(repositories.inventory, repositories.delivery)
    registry = ToolRegistry(context=context)
    registry.register(
        ToolDefinition(
            name="get_order",
            read_only=True,
            description="Retrieve the current customer's order, including its item IDs.",
            arguments_model=GetOrderArguments,
            handler=lambda args: orders.get_order(args.order_id),
        )
    )
    registry.register(
        ToolDefinition(
            name="check_inventory",
            read_only=True,
            description="Check synthetic replacement stock; a zero quantity means out of stock.",
            arguments_model=CheckInventoryArguments,
            handler=lambda args: inventory.check_inventory(args.product_id),
        )
    )
    registry.register(
        ToolDefinition(
            name="estimate_delivery",
            read_only=True,
            description=(
                "Estimate delivery for an in-stock product and region. "
                "Arrival dates are not guaranteed."
            ),
            arguments_model=EstimateDeliveryArguments,
            handler=lambda args: inventory.estimate_delivery(args.product_id, args.region),
        )
    )
    if policy_retriever is not None:
        from react_support.tools.policies import PolicyTools

        policies = PolicyTools(order_service, policy_retriever)
        registry.register(
            ToolDefinition(
                name="get_return_policy",
                read_only=True,
                description="Retrieve cited policy evidence for an authorized order item.",
                arguments_model=GetReturnPolicyArguments,
                handler=lambda args: policies.get_return_policy(
                    args.order_id, args.item_id, args.question
                ),
            )
        )
    return registry
