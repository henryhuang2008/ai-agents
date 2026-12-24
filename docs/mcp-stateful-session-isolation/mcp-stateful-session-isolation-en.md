# Stateful MCP Server Session Isolation Guide in Python (FastMCP + Starlette)

This guide provides a complete implementation of multi-tenant session isolation for a **stateful Streamable HTTP / SSE MCP Server** using the **official Python `mcp` SDK (`FastMCP` + `StreamableHTTPSessionManager`) and `Starlette`**.

This architecture addresses three core security and resource management requirements:

1. **Concurrent Request Isolation**: Uses `ContextVar` to safely pass the authenticated user's `user_id`, `tenant_id`, and roles across async coroutines without global variable pollution.
2. **Session Hijacking Prevention (Session Ownership Binding)**: Binds the server-generated `Mcp-Session-Id` to the authenticated `user_id` during the `initialize` handshake. All subsequent `POST` (tool calls), `GET` (SSE stream reconnection), and `DELETE` (session termination) requests verify ownership to prevent cross-tenant replay attacks.
3. **Automatic Resource Reclamation**: A background daemon task periodically evicts expired session ownership records to prevent memory leaks.

---

## Prerequisites

```bash
pip install "mcp>=1.8.0" starlette uvicorn
```

---

## Complete Server Code (`server.py`)

```python
import asyncio
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Dict, Optional

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send


# ==========================================
# 1. Define Request-Scoped ContextVar (Coroutine-Safe Isolation)
# ==========================================
@dataclass
class UserContext:
    user_id: str
    tenant_id: str
    roles: list[str] = field(default_factory=list)


# Each concurrent HTTP/SSE request maintains its own isolated copy
current_user_ctx: ContextVar[Optional[UserContext]] = ContextVar(
    "current_user_ctx", default=None
)


def get_current_user() -> UserContext:
    """Safely retrieve the authenticated user context inside a tool."""
    user = current_user_ctx.get()
    if user is None:
        raise PermissionError("Unauthorized: Missing user context in session.")
    return user


# ==========================================
# 2. Session Ownership Registry & Anti-Hijacking Store
# ==========================================
@dataclass
class SessionOwnership:
    owner_user_id: str
    tenant_id: str
    created_at: float = field(default_factory=time.time)
    last_active_at: float = field(default_factory=time.time)


class SessionOwnershipRegistry:
    """Maintains strict ownership binding between Mcp-Session-Id and user identity."""

    def __init__(self, ttl_seconds: int = 1800):
        self._sessions: Dict[str, SessionOwnership] = {}
        self._ttl = ttl_seconds

    def bind(self, session_id: str, user: UserContext) -> None:
        self._sessions[session_id] = SessionOwnership(
            owner_user_id=user.user_id,
            tenant_id=user.tenant_id,
        )

    def verify_and_touch(self, session_id: str, user: UserContext) -> bool:
        """Verify whether the requesting user owns the given Session ID."""
        record = self._sessions.get(session_id)
        if not record:
            # If missing (e.g., expired), let the underlying SessionManager return 404
            return True
        if record.owner_user_id != user.user_id or record.tenant_id != user.tenant_id:
            return False
        record.last_active_at = time.time()
        return True

    def remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def cleanup_expired(self) -> int:
        now = time.time()
        expired_ids = [
            sid
            for sid, info in self._sessions.items()
            if (now - info.last_active_at) > self._ttl
        ]
        for sid in expired_ids:
            self._sessions.pop(sid, None)
        return len(expired_ids)


session_registry = SessionOwnershipRegistry(ttl_seconds=1800)


# ==========================================
# 3. Mock Token Verification (Replace with JWT / OAuth2 in Production)
# ==========================================
MOCK_TOKENS: Dict[str, UserContext] = {
    "token-alice": UserContext(
        user_id="user_001", tenant_id="tenant_A", roles=["admin", "reader"]
    ),
    "token-bob": UserContext(
        user_id="user_002", tenant_id="tenant_B", roles=["reader"]
    ),
}


def authenticate_token(auth_header: Optional[str]) -> Optional[UserContext]:
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    token = auth_header.removeprefix("Bearer ").strip()
    return MOCK_TOKENS.get(token)


# ==========================================
# 4. Starlette Authentication & Session Ownership Middleware
# ==========================================
class MCPSessionIsolationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # Only intercept MCP endpoint traffic
        if not request.url.path.startswith("/mcp"):
            return await call_next(request)

        # Step 1: Enforce authentication (never rely on Mcp-Session-Id alone for auth)
        user = authenticate_token(request.headers.get("Authorization"))
        if not user:
            return JSONResponse(
                {"error": "Unauthorized: Invalid or missing Bearer token"},
                status_code=401,
            )

        # Step 2: Validate ownership if an existing Mcp-Session-Id is provided
        incoming_session_id = request.headers.get("Mcp-Session-Id")
        if incoming_session_id:
            if not session_registry.verify_and_touch(incoming_session_id, user):
                return JSONResponse(
                    {
                        "error": "Forbidden: Session ID belongs to another user or tenant"
                    },
                    status_code=403,
                )

        # Step 3: Bind current user info to ContextVar for isolated execution
        token_reset = current_user_ctx.set(user)
        try:
            response = await call_next(request)

            # Step 4: On initialize response, bind the newly minted Mcp-Session-Id to the user
            created_session_id = response.headers.get("Mcp-Session-Id")
            if created_session_id and not incoming_session_id:
                session_registry.bind(created_session_id, user)

            # Step 5: Clean up ownership record when client explicitly terminates session
            if request.method == "DELETE" and incoming_session_id:
                session_registry.remove(incoming_session_id)

            return response
        finally:
            # Always reset ContextVar when the request completes to prevent leakage
            current_user_ctx.reset(token_reset)


# ==========================================
# 5. Stateful MCP Server & Tenant-Isolated Tools
# ==========================================
mcp = FastMCP("Isolated-Stateful-Server")


# Simulated multi-tenant data store
TENANT_DATA = {
    "tenant_A": ["confidential_financials_2026.pdf", "project_a_architecture.md"],
    "tenant_B": ["marketing_plan.docx", "customer_list_region_b.csv"],
}


@mcp.tool()
async def list_tenant_files() -> str:
    """List files belonging to the current user's tenant (Data-Plane Isolation)."""
    user = get_current_user()
    files = TENANT_DATA.get(user.tenant_id, [])
    return f"User: {user.user_id} | Tenant: {user.tenant_id} | Accessible files: {files}"


@mcp.tool()
async def delete_tenant_file(filename: str) -> str:
    """Delete a tenant file (Execution-Time RBAC & Ownership Verification)."""
    user = get_current_user()

    # 1. Role-based access check
    if "admin" not in user.roles:
        raise PermissionError(
            f"Access denied: User {user.user_id} lacks the 'admin' role required to delete files."
        )

    # 2. Tenant resource ownership check
    files = TENANT_DATA.get(user.tenant_id, [])
    if filename not in files:
        return f"Operation failed: File '{filename}' not found under tenant {user.tenant_id}."

    files.remove(filename)
    return f"Success: Admin {user.user_id} deleted '{filename}' from tenant {user.tenant_id}."


# ==========================================
# 6. Configure Stateful StreamableHTTPSessionManager & Lifespan
# ==========================================
# stateless=False enables stateful session management (mints and tracks Mcp-Session-Id)
session_manager = StreamableHTTPSessionManager(
    app=mcp._mcp_server,
    json_response=False,  # Enables SSE streaming and resumability
    stateless=False,
)


async def handle_mcp_asgi(scope: Scope, receive: Receive, send: Send) -> None:
    await session_manager.handle_request(scope, receive, send)


async def periodic_session_cleanup():
    """Background daemon task to evict expired ownership records."""
    while True:
        await asyncio.sleep(300)
        session_registry.cleanup_expired()


@asynccontextmanager
async def lifespan(app: Starlette):
    cleanup_task = asyncio.create_task(periodic_session_cleanup())
    async with session_manager.run():
        try:
            yield
        finally:
            cleanup_task.cancel()


app = Starlette(
    debug=False,
    routes=[Mount("/mcp", app=handle_mcp_asgi)],
    lifespan=lifespan,
)
app.add_middleware(MCPSessionIsolationMiddleware)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

---

## Verification Steps (Anti-Hijacking Test)

Once the server is running, verify session isolation with the following three steps:

1. **Alice Initializes a Session (Obtains `Mcp-Session-Id`)**:
   Send an `initialize` `POST` request with `Authorization: Bearer token-alice`. The server returns `Mcp-Session-Id: <session_id>` in the response headers, and `SessionOwnershipRegistry` locks that ID to `user_001` (`tenant_A`).
2. **Alice Invokes Tools**:
   Call `list_tenant_files` with `token-alice` and `<session_id>` to retrieve only `tenant_A` files; calling `delete_tenant_file` succeeds because Alice holds the `admin` role.
3. **Bob Attempts Replay Hijacking (Triggers `403 Forbidden`)**:
   Even if Bob (`token-bob`) intercepts Alice's `<session_id>` and sends a tool call `POST` or SSE `GET` request using his own valid token, the middleware detects the `owner_user_id` mismatch in `verify_and_touch` and blocks the request with `403 Forbidden`.

---

## Production Deployment Considerations

* **Multi-Replica Session Affinity**: `StreamableHTTPSessionManager` stores active session state in local worker memory. When running multiple workers (e.g., `uvicorn --workers 4`) or multiple Kubernetes pods, configure your ingress gateway (Nginx / Envoy) for **consistent hash routing** based on the `Mcp-Session-Id` header so all requests for a given session reach the same process.
* **Custom `event_store` for Resumability**: If you pass a custom `event_store` to `StreamableHTTPSessionManager` to support SSE stream resumption after network drops, ensure that stored events are also tagged and filtered by `tenant_id` from `ContextVar` during replay.
