"""Explicit live multi-intent check: uv run python scripts/smoke.py."""

import json

from routing_classification.core.config import load_settings
from routing_classification.integrations.llm import LLMClient
from routing_classification.workflow import Application


def run() -> int:
    settings = load_settings()
    if not settings.llm_api_key or not settings.llm_api_key.get_secret_value().strip():
        print(json.dumps({"status": "skipped", "reason": "LLM_API_KEY is not configured."}))
        return 2
    model = LLMClient(settings)
    result = Application(model, settings).run(
        "Where is order ORD-1001, what are the details of product PROD-001, "
        "and what is your return policy?"
    )
    agents = [item.agent for item in result.results]
    tools = [[call.name for call in item.tools] for item in result.results]
    passed = (
        result.status == "completed"
        and agents == ["order_agent", "product_agent", "support_agent"]
        and tools == [["get_order"], ["get_product"], ["get_support_policy"]]
    )
    print(
        json.dumps(
            {
                "status": "passed" if passed else "failed",
                "agents": agents,
                "tools": tools,
                "model_calls": model.model_calls,
                "error_code": result.error.code if result.error else None,
            }
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(run())
