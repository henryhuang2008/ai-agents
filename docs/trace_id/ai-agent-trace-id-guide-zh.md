# AI Agent `trace_id` 全链路透传实战指南

## 1. 核心架构与设计原则

在 AI Agent 系统中，由于调用链路具有**动态分支、异步并发、多 Agent 协同以及工具（Tool/MCP）嵌套调用**的特点，实现 `trace_id` 全链路透传需要结合**上下文隔离**与**跨进程协议**：

1. **入口生成与闭环返回**：
   - 在 API 网关或入口处检查请求头（如 `X-Trace-Id` 或 W3C 标准 `traceparent`），若不存在则生成全局唯一的 `trace_id`。
   - 将 `trace_id` 写入 HTTP Response Header 或返回体中，方便排查用户反馈与 Token 消耗。
2. **进程内异步与多线程透传**：
   - **Python 生态**：使用标准库 `contextvars.ContextVar` 存储 `trace_id`（原生支持 `asyncio` 协程切换）；若涉及线程池，需通过 `contextvars.copy_context().run(...)` 显式传递。
   - **流式响应（SSE）**：在生成异步生成器前捕获当前的 `trace_id`，并在生成器内部重新绑定，防止切换协程上下文导致丢失。
3. **跨节点与多 Agent 协同透传**：
   - **HTTP / RPC 调用**：封装统一的客户端拦截器，在调用下游微服务、RAG 检索或远程 MCP Server 时自动注入 `X-Trace-Id` 请求头。
   - **消息队列（MQ）**：将 `trace_id` 写入消息 Metadata 或 Header 中，消费者拉取消息后第一时间恢复至本地上下文。
   - **多 Agent（A2A）与 MCP**：在主 Agent 派发任务给子 Agent 或调用外部 MCP 时，在协议的 `meta` 或结构化数据包中强制绑定 `trace_id` 与 `parent_span_id`。
4. **可观测性标准与日志规范**：
   - 接入 **OpenTelemetry (OTel)** 或 **Langfuse**，以一次完整会话为 `Trace`，每次 LLM、RAG、Tool 调用为独立的 `Span`。
   - 配置日志过滤器自动提取上下文中的 `trace_id`，统一输出单行 JSON 格式日志。

---

## 2. 落地代码实现：Python + LangChain / LangGraph

### 第一步：上下文管理与日志自动注入 (`trace_context.py`)

```python
import contextvars
import logging
import uuid

# 定义全局上下文变量
trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")

def get_trace_id() -> str:
    tid = trace_id_var.get()
    if not tid:
        tid = uuid.uuid4().hex
        trace_id_var.set(tid)
    return tid

def set_trace_id(tid: str) -> contextvars.Token:
    return trace_id_var.set(tid or uuid.uuid4().hex)

# 日志过滤器：让所有 logger 自动带上 trace_id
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

### 第二步：LangChain / LangGraph 回调与图状态透传 (`agent_tracing.py`)

```python
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.runnables import RunnableConfig
from trace_context import get_trace_id, set_trace_id

logger = logging.getLogger(__name__)

class TraceIdCallbackHandler(AsyncCallbackHandler):
    """在每个 LangGraph 节点、LLM、Tool 触发时，强制确保上下文中存在 trace_id"""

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
    """构建包含 trace_id 元数据和回调的 LangGraph 运行配置"""
    tid = get_trace_id()
    config = dict(base_config) if base_config else {}

    # 1. 注入 metadata，方便 LangSmith / Langfuse 等可观测平台直接检索
    metadata = config.get("metadata", {})
    metadata["trace_id"] = tid
    config["metadata"] = metadata

    # 2. 注入自定义回调，确保同步/异步 Tool 内部日志能拿到 trace_id
    callbacks = list(config.get("callbacks", []))
    callbacks.append(TraceIdCallbackHandler(trace_id=tid))
    config["callbacks"] = callbacks

    return config
```

### 第三步：跨服务透传：Tool 调用外部微服务 / MCP (`http_client.py`)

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
    """检索企业知识库（自动注入 X-Trace-Id 请求头）"""
    resp = await traced_http_client.post("http://rag-service/search", json={"q": query})
    return resp.text
```

### 第四步：API 入口与流式输出（FastAPI + SSE）闭环 (`main.py`)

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
        # 假设 graph 是编译好的 LangGraph 实例
        async for event in graph.astream_events({"messages": [("user", "查一下订单状态")]}, config=config, version="v2"):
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

## 3. 常见避坑点

* **同步 Tool 与线程池**：如果 `@tool` 是同步函数（`def`），LangChain 会将其放入 `ThreadPoolExecutor` 执行。`TraceIdCallbackHandler` 会在节点入口重新绑定上下文；若在 Tool 内部手动开启子线程，需使用 `contextvars.copy_context().run(func)` 包装。
* **多 Agent 跨服务状态传递**：当主图（Supervisor）通过网络调用独立的子 Agent 服务或远程 MCP Server 时，统一使用封装了拦截器的 `traced_http_client` 即可实现跨进程 `trace_id` 串联。
