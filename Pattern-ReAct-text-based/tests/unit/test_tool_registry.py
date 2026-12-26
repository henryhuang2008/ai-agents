import pytest

from react_support.models.business_models import OrderItem
from react_support.tools.registry import ToolDefinition, ToolRegistry
from react_support.tools.schemas import GetOrderArguments, ToolResult


@pytest.fixture
def spy_registry(order_item: OrderItem) -> tuple[ToolRegistry, list[str]]:
    calls: list[str] = []

    def get_order(arguments: GetOrderArguments) -> ToolResult[OrderItem]:
        calls.append(arguments.order_id)
        return ToolResult[OrderItem].success(order_item)

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="get_order",
            description="Read an order.",
            arguments_model=GetOrderArguments,
            handler=get_order,
        )
    )
    return registry, calls


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"order_id": ""},
        {"order_id": " "},
        {"order_id": 12},
        {"order_id": None},
        {"order_id": {"unexpected": True}},
        {"order_id": "ORD-1", "customer_id": "forged"},
        [],
        "raw-json-is-parsed-by-the-agent",
        None,
    ],
)
def test_invalid_arguments_never_execute_handler(
    arguments: object, spy_registry: tuple[ToolRegistry, list[str]]
) -> None:
    registry, calls = spy_registry
    result = registry.execute("get_order", arguments)
    assert not result.ok
    assert result.error.code == "invalid_arguments"
    assert not calls
    assert "forged" not in result.model_dump_json()


@pytest.mark.parametrize(
    "name", ["not_registered", "__import__", "create_replacement", "get_order.bad", None, []]
)
def test_unknown_tools_fail_without_execution(
    name: object, spy_registry: tuple[ToolRegistry, list[str]]
) -> None:
    registry, calls = spy_registry
    result = registry.execute(name, {"order_id": "ORD-1"})
    assert not result.ok and result.error.code == "unknown_tool"
    assert not calls


def test_valid_dispatch_preserves_full_json_data(
    spy_registry: tuple[ToolRegistry, list[str]],
) -> None:
    registry, calls = spy_registry
    result = registry.execute("get_order", {"order_id": " ORD-1 "})
    assert result.ok
    assert calls == ["ORD-1"]
    assert result.data["product_id"] == "HEADPHONES-1"
    assert result.data["quantity"] == 1


def test_descriptions_are_local_validation_metadata(
    spy_registry: tuple[ToolRegistry, list[str]],
) -> None:
    registry, calls = spy_registry
    (description,) = registry.describe()
    assert description.name == "get_order"
    assert description.arguments["required"] == ["order_id"]
    assert description.arguments["additionalProperties"] is False
    assert "customer_id" not in description.arguments["properties"]
    assert not calls


def test_duplicate_tool_registration_does_not_replace_original(
    spy_registry: tuple[ToolRegistry, list[str]],
) -> None:
    registry, calls = spy_registry
    with pytest.raises(ValueError, match="already registered"):
        registry.register(
            ToolDefinition(
                name="get_order",
                description="Replacement handler.",
                arguments_model=GetOrderArguments,
                handler=lambda args: (_ for _ in ()).throw(AssertionError("Must not execute")),
            )
        )
    assert registry.execute("get_order", {"order_id": "ORD-1"}).ok
    assert calls == ["ORD-1"]


def test_unexpected_handler_failure_is_sanitized() -> None:
    registry = ToolRegistry()

    def broken(arguments: GetOrderArguments) -> ToolResult:
        raise RuntimeError("private-error-body")

    registry.register(
        ToolDefinition(
            name="broken",
            description="Synthetic failure.",
            arguments_model=GetOrderArguments,
            handler=broken,
        )
    )
    result = registry.execute("broken", {"order_id": "ORD-1"})
    assert not result.ok
    assert result.error.code == "internal_error"
    assert "private-error-body" not in result.model_dump_json()


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "not.a.tool"},
        {"description": " "},
        {"arguments_model": dict},
        {"handler": None},
    ],
)
def test_invalid_tool_definitions_fail_at_registration(overrides: dict[str, object]) -> None:
    definition = ToolDefinition(
        **{
            "name": "valid_name",
            "description": "A tool.",
            "arguments_model": GetOrderArguments,
            "handler": lambda arguments: ToolResult.success({"value": True}),
            **overrides,
        }
    )
    with pytest.raises(ValueError):
        ToolRegistry().register(definition)


def test_read_only_capability_is_not_coerced_from_text() -> None:
    with pytest.raises(ValueError, match="explicit boolean"):
        ToolRegistry().register(
            ToolDefinition(
                name="test_tool",
                description="Synthetic tool.",
                arguments_model=GetOrderArguments,
                handler=lambda arguments: ToolResult.success({"value": True}),
                read_only="false",
            )
        )
