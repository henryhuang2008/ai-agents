import pytest
from typing import Any, List, Sequence
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool, tool
from langgraph.types import Command
from resilient_langgraph_agent import (
    AgentTelemetryEvent,
    ResilienceConfig,
    create_resilient_agent,
)


class ScriptedMockChatModel(BaseChatModel):
    """
    Deterministic mock ChatModel that replays a scripted sequence of AIMessages.
    Supports both tool-bound invocations and plain fallback summary invocations.
    """
    scripted_responses: List[AIMessage]
    call_index: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted-mock-chat-model"

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: Any = None,
        **kwargs: Any,
    ) -> Runnable[Any, BaseMessage]:
        return self

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: List[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.call_index >= len(self.scripted_responses):
            reply = AIMessage(content="Fallback summary: execution halted safely.")
        else:
            reply = self.scripted_responses[self.call_index]
            self.call_index += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])


@pytest.mark.asyncio
async def test_semantic_retry_and_context_pruning():
    """
    Verify that a ValueError triggers LLM self-correction (semantic_retry),
    and once the retry succeeds, the failed attempt messages are pruned.
    """
    events: List[AgentTelemetryEvent] = []
    call_count = 0

    @tool
    async def parse_date_tool(date_str: str) -> str:
        """Parse date in YYYY-MM-DD format."""
        nonlocal call_count
        call_count += 1
        if "/" in date_str:
            raise ValueError("Use '-' instead of '/'")
        return f"Parsed date: {date_str}"

    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            # Turn 1: Model passes invalid format -> triggers ValueError
            AIMessage(
                content="",
                tool_calls=[{"name": "parse_date_tool", "args": {"date_str": "2026/12/18"}, "id": "call_1"}],
            ),
            # Turn 2: Model fixes format -> succeeds and triggers context pruning
            AIMessage(
                content="",
                tool_calls=[{"name": "parse_date_tool", "args": {"date_str": "2026-12-18"}, "id": "call_2"}],
            ),
            # Turn 3: Model gives final answer
            AIMessage(content="Successfully parsed 2026-12-18."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[parse_date_tool],
        config=ResilienceConfig(
            enable_context_pruning=True,
            on_event=events.append,
        ),
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="Parse December 18, 2026")]},
        config={"configurable": {"thread_id": "test_semantic_1"}},
    )

    assert call_count == 2
    assert result["messages"][-1].content == "Successfully parsed 2026-12-18."

    event_types = [e.event_type for e in events]
    assert "semantic_retry" in event_types
    assert "context_pruned" in event_types

    # Verify failed tool call (call_1) was pruned from message history
    remaining_contents = [str(m.content) for m in result["messages"]]
    assert not any("Invalid arguments" in c for c in remaining_contents)


@pytest.mark.asyncio
async def test_loop_blocking_and_circuit_breaker():
    """
    Verify that repeating the exact same failing tool call is blocked by SHA-256
    signature deduplication and eventually trips the circuit breaker fallback.
    """
    events: List[AgentTelemetryEvent] = []
    actual_executions = 0

    @tool
    async def fragile_api(query: str) -> str:
        """Query external API."""
        nonlocal actual_executions
        actual_executions += 1
        raise ValueError("Bad query syntax")

    # Model stubbornly repeats the exact same failing call 3 times
    repeated_call = AIMessage(
        content="",
        tool_calls=[{"name": "fragile_api", "args": {"query": "bad_input"}, "id": "call_dup"}],
    )
    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            repeated_call,
            repeated_call,
            repeated_call,
            AIMessage(content="Circuit breaker summary: unable to query API."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[fragile_api],
        config=ResilienceConfig(
            max_consecutive_errors=3,
            enable_human_in_loop=False,
            on_event=events.append,
        ),
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="Run query")]},
        config={"configurable": {"thread_id": "test_loop_1"}},
    )

    # Tool function should only execute ONCE; subsequent duplicates are blocked before execution
    assert actual_executions == 1
    assert "Circuit breaker summary" in result["messages"][-1].content

    event_types = [e.event_type for e in events]
    assert event_types.count("loop_blocked") == 2
    assert "circuit_break" in event_types


@pytest.mark.asyncio
async def test_tool_fallback_substitution():
    """
    Verify that when a primary tool raises a fatal PermissionError, the agent
    receives a hint to switch to the configured backup tool and succeeds.
    """
    events: List[AgentTelemetryEvent] = []

    @tool
    async def primary_db(item_id: str) -> str:
        """Primary database lookup."""
        raise PermissionError("Read access denied")

    @tool
    async def backup_cache(item_id: str) -> str:
        """Backup cache lookup."""
        return f"Cached data for {item_id}"

    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "primary_db", "args": {"item_id": "A1"}, "id": "call_p1"}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "backup_cache", "args": {"item_id": "A1"}, "id": "call_b1"}],
            ),
            AIMessage(content="Retrieved Cached data for A1 from backup."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[primary_db, backup_cache],
        config=ResilienceConfig(
            fallback_tools={"primary_db": "backup_cache"},
            on_event=events.append,
        ),
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="Get item A1")]},
        config={"configurable": {"thread_id": "test_fallback_1"}},
    )

    assert result["messages"][-1].content == "Retrieved Cached data for A1 from backup."
    assert any(e.event_type == "tool_fallback" and e.tool_name == "primary_db" for e in events)


@pytest.mark.asyncio
async def test_max_steps_circuit_breaker():
    """
    Verify that exceeding max_steps halts execution and routes to the fallback summary node.
    """
    events: List[AgentTelemetryEvent] = []

    @tool
    async def step_tool(n: int) -> str:
        """Increment step."""
        return f"Step {n} ok"

    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            AIMessage(content="", tool_calls=[{"name": "step_tool", "args": {"n": 1}, "id": "c1"}]),
            AIMessage(content="", tool_calls=[{"name": "step_tool", "args": {"n": 2}, "id": "c2"}]),
            AIMessage(content="", tool_calls=[{"name": "step_tool", "args": {"n": 3}, "id": "c3"}]),
            AIMessage(content="Halted due to max steps limit."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[step_tool],
        config=ResilienceConfig(
            max_steps=3,
            on_event=events.append,
        ),
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="Keep stepping")]},
        config={"configurable": {"thread_id": "test_steps_1"}},
    )

    assert "Halted due to max steps limit." in result["messages"][-1].content
    assert any(e.event_type == "circuit_break" for e in events)


@pytest.mark.asyncio
async def test_human_in_the_loop_interrupt_and_resume():
    """
    Verify that an unrecoverable error without a backup tool suspends the graph
    via interrupt() and resumes cleanly after receiving human guidance.
    """
    @tool
    async def restricted_action(target: str) -> str:
        """Perform restricted action."""
        if target == "prod":
            raise PermissionError("Production requires approval")
        return f"Executed on {target}"

    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "restricted_action", "args": {"target": "prod"}, "id": "c_prod"}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "restricted_action", "args": {"target": "staging"}, "id": "c_stg"}],
            ),
            AIMessage(content="Completed on staging per human guidance."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[restricted_action],
        config=ResilienceConfig(enable_human_in_loop=True),
    )

    thread_cfg = {"configurable": {"thread_id": "test_hitl_1"}}

    # First run suspends at human_node
    paused_state = await agent.ainvoke(
        {"messages": [HumanMessage(content="Deploy to prod")]},
        config=thread_cfg,
    )
    assert "__interrupt__" in paused_state

    # Resume execution with human guidance
    final_state = await agent.ainvoke(
        Command(resume="Use staging instead"),
        config=thread_cfg,
    )
    assert final_state["messages"][-1].content == "Completed on staging per human guidance."


@pytest.mark.asyncio
async def test_idempotency_key_reuses_completed_mutation_receipt():
    """
    Verify that a repeated logical mutation receives the same idempotency key
    and does not execute the tool I/O twice.
    """
    events: List[AgentTelemetryEvent] = []
    mutations = 0
    received_keys: List[str] = []

    @tool
    async def create_refund(order_id: str, idempotency_key: str) -> str:
        """Create a refund for an order exactly once."""
        nonlocal mutations
        received_keys.append(idempotency_key)
        mutations += 1
        return f"Refund created for {order_id}"

    mock_llm = ScriptedMockChatModel(
        scripted_responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "create_refund", "args": {"order_id": "A1"}, "id": "refund_1"}],
            ),
            AIMessage(content="Refund A1 created."),
            AIMessage(
                content="",
                tool_calls=[{"name": "create_refund", "args": {"order_id": "A1"}, "id": "refund_2"}],
            ),
            AIMessage(content="Refund A1 already exists."),
        ]
    )

    agent = create_resilient_agent(
        llm=mock_llm,
        tools=[create_refund],
        config=ResilienceConfig(on_event=events.append),
    )
    thread_cfg = {"configurable": {"thread_id": "test_idempotency_1"}}

    first = await agent.ainvoke(
        {"messages": [HumanMessage(content="Create refund A1")]},
        config=thread_cfg,
    )
    second = await agent.ainvoke(
        {"messages": [HumanMessage(content="Create the same refund A1 again")]},
        config=thread_cfg,
    )

    assert first["messages"][-1].content == "Refund A1 created."
    assert any("IDEMPOTENCY_HIT" in str(message.content) for message in second["messages"])
    assert mutations == 1
    assert len(received_keys) == 1
    assert received_keys[0].startswith("agent-action:")
    assert any(e.event_type == "idempotency_hit" for e in events)
