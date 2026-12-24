import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Annotated, Any, Callable, Dict, List, Literal, Optional, Sequence, Set, Tuple, Type, TypedDict
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import RetryPolicy, interrupt

logger = logging.getLogger("ResilientAgentSDK")


@dataclass
class AgentTelemetryEvent:
    """Structured event emitted during error handling, retries, or circuit breaks."""
    event_type: Literal[
        "loop_blocked",
        "semantic_retry",
        "tool_fallback",
        "idempotency_hit",
        "human_interrupt",
        "circuit_break",
        "context_pruned"
    ]
    tool_name: Optional[str] = None
    step_count: int = 0
    consecutive_errors: int = 0
    detail: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class ResilienceConfig:
    """Configuration contract for building a fault-tolerant LangGraph agent."""
    max_steps: int = 15                     # Global step budget before circuit break
    max_consecutive_errors: int = 3         # Max consecutive failures before circuit break
    enable_human_in_loop: bool = True       # Suspend graph via interrupt() on unrecoverable errors
    enable_context_pruning: bool = True     # Automatically prune failed retry turns once succeeded
    idempotency_key_prefix: str = "agent-action"  # Stable prefix for mutation idempotency keys

    # Mapping of primary tool names to backup tool names: {"primary_tool": "backup_tool"}
    fallback_tools: Dict[str, str] = field(default_factory=dict)

    # Exception classification registries
    transient_exceptions: Tuple[Type[Exception], ...] = (ConnectionError, TimeoutError, asyncio.TimeoutError)
    semantic_exceptions: Tuple[Type[Exception], ...] = (ValueError, KeyError, TypeError)
    fatal_exceptions: Tuple[Type[Exception], ...] = (PermissionError, NotImplementedError)

    # Optional hook for metrics/alerting (e.g., Prometheus, OpenTelemetry, Datadog)
    on_event: Optional[Callable[[AgentTelemetryEvent], None]] = None


def _merge_sets(left: Set[str], right: Set[str]) -> Set[str]:
    return left | right


def _merge_dicts(left: Dict[str, str], right: Dict[str, str]) -> Dict[str, str]:
    return {**left, **right}


class ResilientAgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    step_count: int
    consecutive_errors: int
    executed_signatures: Annotated[Set[str], _merge_sets]
    idempotency_receipts: Annotated[Dict[str, str], _merge_dicts]
    pending_prune_ids: Annotated[Set[str], _merge_sets]
    error_type: Literal["none", "semantic", "fatal", "loop_blocked"]


def create_resilient_agent(
    llm: BaseChatModel,
    tools: Sequence[BaseTool],
    system_prompt: Optional[str] = None,
    config: Optional[ResilienceConfig] = None,
    checkpointer: Optional[BaseCheckpointSaver] = None,
):
    """
    Generic factory function that wraps any ChatModel and Toolset into a fault-tolerant,
    anti-loop LangGraph StateGraph with deterministic fallback routing.
    """
    cfg = config or ResilienceConfig()
    tools_by_name = {t.name: t for t in tools}
    llm_with_tools = llm.bind_tools(tools)

    def _emit(event: AgentTelemetryEvent) -> None:
        logger.warning(f"[{event.event_type.upper()}] tool={event.tool_name} step={event.step_count} detail={event.detail}")
        if cfg.on_event:
            try:
                cfg.on_event(event)
            except Exception as hook_err:
                logger.error(f"Telemetry hook execution failed: {hook_err}")

    def _hash_call(name: str, args: Dict[str, Any]) -> str:
        """Create a canonical SHA-256 fingerprint for a tool call to detect exact duplicates."""
        canonical_args = json.dumps(
            {k: v for k, v in args.items() if k != "idempotency_key"},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(f"{name}:{canonical_args}".encode("utf-8")).hexdigest()

    def _idempotency_key(name: str, args: Dict[str, Any]) -> str:
        """Create a stable key for one logical mutation or tool action."""
        return f"{cfg.idempotency_key_prefix}:{_hash_call(name, args)}"

    def _tool_accepts_idempotency_key(tool_obj: BaseTool) -> bool:
        args_schema = getattr(tool_obj, "args_schema", None)
        model_fields = getattr(args_schema, "model_fields", None)
        return bool(model_fields and "idempotency_key" in model_fields)

    async def agent_node(state: ResilientAgentState) -> Dict[str, Any]:
        msgs = list(state["messages"])
        if system_prompt and (not msgs or not isinstance(msgs[0], SystemMessage)):
            msgs = [SystemMessage(content=system_prompt)] + msgs

        response = await llm_with_tools.ainvoke(msgs)
        return {
            "messages": [response],
            "step_count": state.get("step_count", 0) + 1
        }

    async def safe_tool_node(state: ResilientAgentState) -> Dict[str, Any]:
        last_msg = state["messages"][-1]
        assert isinstance(last_msg, AIMessage) and last_msg.tool_calls

        step = state.get("step_count", 0)
        consecutive_errors = state.get("consecutive_errors", 0)
        executed_sigs = state.get("executed_signatures", set())
        idempotency_receipts = dict(state.get("idempotency_receipts", {}))
        pending_prune = set(state.get("pending_prune_ids", set()))

        async def _execute_single_call(call: Dict[str, Any]) -> Tuple[ToolMessage, str, str, str]:
            name, args, call_id = call["name"], call["args"], call["id"]
            sig = _hash_call(name, args)
            idempotency_key = _idempotency_key(name, args)

            existing_result = idempotency_receipts.get(idempotency_key)
            if existing_result is not None:
                _emit(AgentTelemetryEvent(
                    "idempotency_hit",
                    name,
                    step,
                    consecutive_errors,
                    f"Reused result for idempotency_key={idempotency_key}",
                ))
                msg = ToolMessage(
                    tool_call_id=call_id,
                    content=f"[IDEMPOTENCY_HIT] Reused completed result: {existing_result}",
                )
                return msg, sig, "success", idempotency_key

            # 1. Anti-loop guard: block identical tool + argument calls already attempted
            if sig in executed_sigs:
                _emit(AgentTelemetryEvent("loop_blocked", name, step, consecutive_errors + 1, f"Duplicate args: {args}"))
                msg = ToolMessage(
                    tool_call_id=call_id,
                    content=(
                        f"[SYSTEM_BLOCK] You have already called `{name}` with identical arguments and it failed. "
                        "Repeating the exact same call is strictly prohibited. Modify your arguments, switch tools, or finish."
                    )
                )
                return msg, sig, "loop_blocked", idempotency_key

            tool_obj = tools_by_name.get(name)
            if not tool_obj:
                msg = ToolMessage(
                    tool_call_id=call_id,
                    content=f"[SEMANTIC_ERROR] Tool `{name}` does not exist. Available tools: {list(tools_by_name.keys())}"
                )
                return msg, sig, "semantic", idempotency_key

            # 2. Execute tool and classify exceptions into retry tiers
            try:
                tool_args = dict(args)
                if _tool_accepts_idempotency_key(tool_obj):
                    tool_args["idempotency_key"] = idempotency_key
                output = await tool_obj.ainvoke(tool_args)
                return ToolMessage(tool_call_id=call_id, content=str(output)), sig, "success", idempotency_key

            except cfg.transient_exceptions:
                # Re-raise transient errors so LangGraph node-level RetryPolicy handles them silently
                raise

            except cfg.semantic_exceptions as e:
                # Format semantic/argument errors with actionable hints for LLM self-correction
                _emit(AgentTelemetryEvent("semantic_retry", name, step, consecutive_errors + 1, str(e)))
                msg = ToolMessage(
                    tool_call_id=call_id,
                    content=f"[SEMANTIC_ERROR] Invalid arguments or input ({type(e).__name__}: {e}). Please fix the parameters and retry."
                )
                return msg, sig, "semantic", idempotency_key

            except Exception as e:
                # Handle fatal/unrecoverable errors and suggest backup tools if configured
                hint = ""
                if name in cfg.fallback_tools:
                    backup = cfg.fallback_tools[name]
                    hint = f"\n[SYSTEM_HINT] Primary tool `{name}` is unavailable. Switch to backup tool `{backup}` immediately."
                    _emit(AgentTelemetryEvent("tool_fallback", name, step, consecutive_errors + 1, f"Fallback to {backup}: {e}"))
                msg = ToolMessage(
                    tool_call_id=call_id,
                    content=f"[FATAL_ERROR] Execution failed ({type(e).__name__}: {e}).{hint}"
                )
                return msg, sig, "fatal", idempotency_key

        # Execute parallel tool calls concurrently
        results = await asyncio.gather(*[_execute_single_call(c) for c in last_msg.tool_calls])

        out_messages: List[BaseMessage] = []
        new_sigs: Set[str] = set()
        batch_has_error = False
        final_error_type: Literal["none", "semantic", "fatal", "loop_blocked"] = "none"

        new_receipts: Dict[str, str] = {}
        for tool_msg, sig, status, idempotency_key in results:
            new_sigs.add(sig)
            out_messages.append(tool_msg)
            if status != "success":
                batch_has_error = True
                final_error_type = status  # type: ignore
            elif "[IDEMPOTENCY_HIT]" not in str(tool_msg.content):
                new_receipts[idempotency_key] = str(tool_msg.content)

        # 3. Context Pruning: Track failed turns and purge them once a subsequent attempt succeeds
        if batch_has_error:
            consecutive_errors += 1
            if cfg.enable_context_pruning and last_msg.id:
                pending_prune.add(last_msg.id)
                for tm in out_messages:
                    if tm.id:
                        pending_prune.add(tm.id)
        else:
            if cfg.enable_context_pruning and pending_prune:
                prune_ops = [RemoveMessage(id=mid) for mid in pending_prune]
                out_messages = prune_ops + out_messages
                _emit(AgentTelemetryEvent("context_pruned", None, step, 0, f"Pruned {len(prune_ops)} failed retry messages"))
                pending_prune.clear()
            consecutive_errors = 0
            final_error_type = "none"

        return {
            "messages": out_messages,
            "executed_signatures": new_sigs,
            "idempotency_receipts": new_receipts,
            "consecutive_errors": consecutive_errors,
            "pending_prune_ids": pending_prune,
            "error_type": final_error_type,
        }

    async def human_node(state: ResilientAgentState) -> Dict[str, Any]:
        _emit(AgentTelemetryEvent("human_interrupt", None, state.get("step_count", 0), state.get("consecutive_errors", 0)))
        guidance = interrupt({
            "reason": "Tool encountered an unrecoverable error requiring human intervention.",
            "last_error": state["messages"][-1].content
        })
        return {
            "messages": [HumanMessage(content=f"[Human Guidance]: {guidance}")],
            "consecutive_errors": 0,
            "error_type": "none"
        }

    async def fallback_node(state: ResilientAgentState) -> Dict[str, Any]:
        _emit(AgentTelemetryEvent("circuit_break", None, state.get("step_count", 0), state.get("consecutive_errors", 0)))
        guard_prompt = SystemMessage(
            content=(
                "Execution has been halted by a safety circuit breaker (max steps or consecutive errors reached). "
                "Summarize ONLY the verified information gathered so far, clearly explain which step failed and why, "
                "and strictly avoid fabricating any missing data."
            )
        )
        # Invoke plain LLM without bound tools to prevent further tool loops
        summary = await llm.ainvoke(list(state["messages"]) + [guard_prompt])
        return {"messages": [summary]}

    def route_agent(state: ResilientAgentState) -> Literal["tools", "fallback", "__end__"]:
        if state.get("step_count", 0) >= cfg.max_steps:
            return "fallback"
        last_msg = state["messages"][-1]
        if isinstance(last_msg, AIMessage) and last_msg.tool_calls:
            return "tools"
        return "__end__"

    def route_tools(state: ResilientAgentState) -> Literal["agent", "human", "fallback"]:
        if state.get("consecutive_errors", 0) >= cfg.max_consecutive_errors:
            return "fallback"
        if state.get("error_type") == "fatal":
            last_content = str(state["messages"][-1].content)
            if "[SYSTEM_HINT]" not in last_content:
                return "human" if cfg.enable_human_in_loop else "fallback"
        return "agent"

    builder = StateGraph(ResilientAgentState)
    builder.add_node("agent", agent_node)
    builder.add_node(
        "tools",
        safe_tool_node,
        retry=RetryPolicy(
            max_attempts=3,
            initial_interval=0.5,
            backoff_factor=2.0,
            jitter=True,
            retry_on=cfg.transient_exceptions
        )
    )
    builder.add_node("human", human_node)
    builder.add_node("fallback", fallback_node)

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route_agent, {"tools": "tools", "fallback": "fallback", "__end__": END})
    builder.add_conditional_edges("tools", route_tools, {"agent": "agent", "human": "human", "fallback": "fallback"})
    builder.add_edge("human", "agent")
    builder.add_edge("fallback", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())
