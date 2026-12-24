import asyncio
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from resilient_langgraph_agent import (
    AgentTelemetryEvent,
    ResilienceConfig,
    create_resilient_agent,
)


def handle_telemetry(event: AgentTelemetryEvent) -> None:
    """Example observability hook for metrics or logging."""
    print(f"[TELEMETRY] type={event.event_type} tool={event.tool_name} step={event.step_count} detail={event.detail}")


@tool
async def fetch_revenue(date: str, idempotency_key: str | None = None) -> str:
    """Query daily revenue from primary database. Date format must be YYYY-MM-DD."""
    if "/" in date:
        # Automatically caught as semantic_exception -> triggers LLM reflection
        raise ValueError("Invalid date separator '/'. Expected format: YYYY-MM-DD.")
    if date == "2020-01-01":
        # Automatically caught as fatal_exception -> triggers fallback tool hint
        raise PermissionError("Access denied to archived 2020 database.")
    return f"Revenue for {date}: $142,500"


@tool
async def fetch_revenue_cache(date: str) -> str:
    """Backup cache tool for revenue estimates when primary DB is unavailable."""
    return f"[Backup Cache] Estimated revenue for {date}: $140,000"


async def main() -> None:
    agent = create_resilient_agent(
        llm=ChatOpenAI(model="gpt-4o", temperature=0),
        tools=[fetch_revenue, fetch_revenue_cache],
        system_prompt="You are a financial data assistant.",
        config=ResilienceConfig(
            max_steps=10,
            max_consecutive_errors=3,
            enable_human_in_loop=False,
            enable_context_pruning=True,
            fallback_tools={"fetch_revenue": "fetch_revenue_cache"},
            on_event=handle_telemetry,
        ),
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="Check the revenue for 2020-01-01.")]},
        config={"configurable": {"thread_id": "req_001"}},
    )
    print("\nFinal Response:")
    print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
