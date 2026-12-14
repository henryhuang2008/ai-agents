"""Host the FastAPI MCP server. Run with uv run python -m order_mcp.server."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP

from order_mcp.tools import register_tools


def create_app() -> FastAPI:
    mcp = FastMCP(
        "Mock Order Support",
        stateless_http=True,
        json_response=False,
        streamable_http_path="/",
    )
    register_tools(mcp)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="Mock Order Support MCP", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.mount("/mcp", mcp_app)
    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8000, log_level="info")
