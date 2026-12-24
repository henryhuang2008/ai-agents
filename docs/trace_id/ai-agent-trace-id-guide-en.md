# AI Agent End-to-End `trace_id` Propagation Guide

## 1. Core Architecture & Design Principles

In AI Agent systems—characterized by **dynamic branching, async concurrency, multi-agent collaboration, and nested tool/MCP calls**—achieving end-to-end `trace_id` propagation requires combining **in-process context isolation** with **cross-process protocol injection**.

### Key Stages:
1. **Gateway Ingress & Egress Loop**:
   - Check incoming headers (`X-Trace-Id` or W3C `traceparent`) at the API Gateway. Generate a globally unique `trace_id` if absent.
   - Return `trace_id` in the HTTP Response Header or payload so frontend/users can report issues with an exact lookup ID.
2. **In-Process Async & Thread Isolation**:
   - **Python**: Use `contextvars.ContextVar` (natively supports `asyncio` coroutines). For thread pools, explicitly pass context via `contextvars.copy_context().run(...)`.
   - **Streaming (SSE)**: Capture the active `trace_id` before creating the async generator and re-bind it inside the generator loop to prevent context loss across coroutine switches.
3. **Cross-Service & Multi-Agent Propagation**:
   - **HTTP / RPC Clients**: Inject `X-Trace-Id` automatically via client interceptors/event hooks when calling RAG services, databases, or remote MCP servers.
   - **Message Queues (MQ)**: Serialize `trace_id` into message headers/metadata and restore it upon consumption.
   - **Agent-to-Agent (A2A) & MCP**: Bind `trace_id` and `parent_span_id` inside structured protocol metadata (`meta` / `ContextPack`).
4. **Observability & Structured Logging**:
   - Integrate with **OpenTelemetry (OTel)** or **Langfuse** to map a user session to a `Trace` and each LLM/Tool/RAG step to a `Span`.
   - Format all logs as single-line JSON containing `trace_id`.

---

## 2. Production Implementation: Python + LangChain / LangGraph

### Step 1: Context Management & Auto-Injected Logging (`trace_context.py`)

```python
import contextvars
import logging
import uuid

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")

def get_trace_id() -> str:
    tid = trace_id_var.get()
    if not tid:
        tid = uuid.uuid4().hex
        trace_id_var.set(tid)
    return tid

def set_trace_id(tid: str) -> contextvars.Token:
    return trace_id_var.set(tid or uuid.uuid4().hex)

class TraceIdLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id_var.get() or "no-trace"
        return True

def setup_logging():
    handler = logging.StreamHandler()
    handler.addFilter(TraceIdLogFilter())
    formatter = logging.Formatter(
        '{"time": "%(asctime)s", "level": "%(levelname)s", "trace_id": "%(trace_id)s", "msg": "%(message)s"}'
    )
    handler.setFormatter(formatter)
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(handler)
```

### Step 2: LangChain / LangGraph Callback & Config Propagation (`agent_tracing.py`)

```python
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.runnables import RunnableConfig
from trace_context import get_trace_id, set_trace_id

logger = logging.getLogger(__name__)

class TraceIdCallbackHandler(AsyncCallbackHandler):
    """Forces trace_id synchronization across every LangGraph node, LLM, and Tool."""

    def __init__(self, trace_id: str):
        self.trace_id = trace_id

    def _ensure_context(self):
        set_trace_id(self.trace_id)

    async def on_chain_start(self, serialized: Dict[str, Any], inputs: Dict[str, Any], *, run_id: UUID, **kwargs: Any) -> None:
        self._ensure_context()
        name = kwargs.get("name") or (serialized.get("name") if serialized else "Chain")
        logger.info(f"[Node Start] {name} | run_id={run_id}")

    async def on_llm_start(self, serialized: Dict[str, Any], prompts: List[str], *, run_id: UUID, **kwargs: Any) -> None:
        self._ensure_context()
        logger.info(f"[LLM Start] run_id={run_id}")

    async def on_tool_start(self, serialized: Dict[str, Any], input_str: str, *, run_id: UUID, **kwargs: Any) -> None:
        self._ensure_context()
        tool_name = serialized.get("name", "unknown_tool")
        logger.info(f"[Tool Start] {tool_name} | input={input_str}")

def build_traced_config(base_config: Optional[RunnableConfig] = None) -> RunnableConfig:
    """Builds a RunnableConfig with trace_id metadata and callback handler."""
    tid = get_trace_id()
    config = dict(base_config) if base_config else {}

    metadata = config.get("metadata", {})
    metadata["trace_id"] = tid
    config["metadata"] = metadata

    callbacks = list(config.get("callbacks", []))
    callbacks.append(TraceIdCallbackHandler(trace_id=tid))
    config["callbacks"] = callbacks

    return config
```

### Step 3: Cross-Service HTTP / MCP Tool Propagation (`http_client.py`)

```python
import httpx
from langchain_core.tools import tool
from trace_context import get_trace_id

async def inject_trace_header(request: httpx.Request):
    request.headers["X-Trace-Id"] = get_trace_id()

traced_http_client = httpx.AsyncClient(
    event_hooks={"request": [inject_trace_header]},
    timeout=30.0
)

@tool
async def query_knowledge_base(query: str) -> str:
    """Query enterprise knowledge base with automatic X-Trace-Id header."""
    resp = await traced_http_client.post("http://rag-service/search", json={"q": query})
    return resp.text
```

### Step 4: FastAPI Gateway & SSE Streaming Loop (`main.py`)

```python
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from trace_context import set_trace_id, get_trace_id, setup_logging, trace_id_var
from agent_tracing import build_traced_config

setup_logging()
app = FastAPI()

@app.middleware("http")
async def trace_id_middleware(request: Request, call_next):
    incoming_tid = request.headers.get("X-Trace-Id") or uuid.uuid4().hex
    token = set_trace_id(incoming_tid)
    try:
        response = await call_next(request)
        response.headers["X-Trace-Id"] = get_trace_id()
        return response
    finally:
        trace_id_var.reset(token)

@app.post("/chat/stream")
async def chat_stream(request: Request):
    tid = get_trace_id()
    config = build_traced_config({"configurable": {"thread_id": "user_123"}})

    async def event_generator():
        set_trace_id(tid)
        # Assuming `graph` is your compiled LangGraph instance
        async for event in graph.astream_events({"messages": [("user", "Check order status")]}, config=config, version="v2"):
            if event["event"] == "on_chat_model_stream":
                chunk = event["data"]["chunk"].content
                if chunk:
                    yield f"data: {chunk}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"X-Trace-Id": tid}
    )
```

---

## 3. Common Pitfalls

* **Sync Tools & Thread Pools**: If `@tool` is a synchronous function (`def`), LangChain executes it inside a `ThreadPoolExecutor`. `TraceIdCallbackHandler` re-binds the context at node entry; if you spawn custom threads inside a tool, wrap the target function with `contextvars.copy_context().run(func)`.
* **Multi-Agent Cross-Service Calls**: When a Supervisor graph invokes standalone sub-agent services or remote MCP servers over HTTP, use the shared `traced_http_client` to keep `trace_id` intact across process boundaries.
