"""Verify real LangSmith writes/redaction with synthetic spans, without model API calls."""

import json
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langchain_core.tools import StructuredTool

from app.core.config import get_settings
from app.core.tracing import trace_configuration_error, trace_run
from app.llm.gateway import LLMGateway
from app.llm.langchain_adapter import GatewayChatModel
from app.llm.registry import ModelProfile
from tests.live.trace_verification import TraceVerifier


def main() -> None:
    settings = get_settings().model_copy(update={"langsmith_tracing": True})
    if issue := trace_configuration_error(settings):
        raise SystemExit(issue)
    verifier = TraceVerifier(settings)

    def probe_tool(marker: str) -> str:
        return "ready"

    tool = StructuredTool.from_function(
        probe_tool, name="trace_probe_tool", description="Synthetic instrumentation probe."
    )

    async def fixture_transport(**kwargs: Any) -> Any:
        return {"choices": [{"finish_reason": "stop", "message": {"content": "ready"}}]}

    model = GatewayChatModel(
        gateway=LLMGateway(
            ModelProfile("protocol-probe", "protocol-probe", "https://example.invalid"),
            transport=fixture_transport,
        )
    )

    def probe(value: str, config: RunnableConfig) -> str:
        assert tool.invoke({"marker": "synthetic"}, config=config) == "ready"
        response = model.invoke(
            [HumanMessage(content="synthetic instrumentation probe")], config=config
        )
        assert response.content == "ready"
        return "ready"

    with trace_run(
        settings,
        uuid.uuid4(),
        {"verification": "synthetic-protocol-no-provider-call"},
        client_factory=verifier.client_factory,
    ) as config:
        if not config["callbacks"]:
            raise SystemExit("Tracing initialization failed")
        assert RunnableLambda(probe).invoke("synthetic trace probe", config=config) == "ready"
    print(json.dumps({**verifier.verify(), "model_api_calls": 0}))


if __name__ == "__main__":
    main()
