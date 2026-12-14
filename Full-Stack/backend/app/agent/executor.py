import json
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ValidationError

from app.agent.store import RunStore
from app.agent.tools.common import ToolContext, ToolInputError
from app.agent.tools.deployments import list_deployments
from app.agent.tools.logs import search_logs
from app.agent.tools.metrics import get_service_health
from app.agent.tools.runbooks import search_runbooks
from app.data.contracts import DeploymentQuery, HealthQuery, LogQuery, RunbookQuery
from app.llm.errors import GatewayError

DEFINITIONS: dict[str, tuple[type[BaseModel], Any, str]] = {
    "list_deployments": (
        DeploymentQuery,
        list_deployments,
        "List deployments within the fixed investigation scope.",
    ),
    "search_logs": (
        LogQuery,
        search_logs,
        "Search logs in the fixed scope; use literal keywords or error codes.",
    ),
    "get_service_health": (
        HealthQuery,
        get_service_health,
        "Inspect observed metric windows and missing telemetry.",
    ),
    "search_runbooks": (
        RunbookQuery,
        search_runbooks,
        "Retrieve procedural guidance by keywords for the selected service.",
    ),
}


def tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": schema.model_json_schema(),
            },
        }
        for name, (schema, _, description) in DEFINITIONS.items()
    ]


class ToolExecutor:
    def __init__(self, store: RunStore) -> None:
        self.store = store

    def run(
        self, name: str, arguments: dict[str, Any], key: str, config: RunnableConfig
    ) -> dict[str, Any]:
        self.store.guard()
        if cached := self.store.cached_tool(key, name, arguments):
            return cached
        self.store.event(f"tool/{key}/start", "tool.started", f"Checking {name}.", tool=name)
        result: dict[str, Any]
        try:
            if name not in DEFINITIONS:
                raise ToolInputError("Only registered read-only tools are available")
            schema, operation, description = DEFINITIONS[name]
            query = schema.model_validate(arguments)
            scope = self.store.scope
            if getattr(query, "service", None) != scope.service:
                raise ToolInputError("Service is outside the investigation scope")
            if hasattr(query, "environment") and query.environment != scope.environment:
                raise ToolInputError("Environment is outside the investigation scope")
            if hasattr(query, "time_range") and not (
                scope.time_range.start
                <= query.time_range.start
                < query.time_range.end
                <= scope.time_range.end
            ):
                raise ToolInputError("Time range is outside the investigation scope")

            def invoke(**kwargs: Any) -> dict[str, Any]:
                validated = schema.model_validate(kwargs)
                with self.store.factory() as db:
                    return cast(
                        dict[str, Any],
                        operation(ToolContext(db, scope.dataset_id), validated).model_dump(
                            mode="json"
                        ),
                    )

            tool = StructuredTool.from_function(
                invoke, name=name, description=description, args_schema=schema
            )
            result = tool.invoke(arguments, config=config)
            if len(json.dumps(result)) > 24000:
                raise ToolInputError(
                    "Tool result is too large; narrow the query or reduce its limit"
                )
        except (ValidationError, ToolInputError):
            result = {"error": "Invalid tool request. Use bounded queries within the fixed scope."}
        except GatewayError:
            raise
        return self.store.save_tool(key, name, arguments, result)
