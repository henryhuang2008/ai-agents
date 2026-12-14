"""Bound incoming bodies before FastAPI parses them, including chunked requests."""

import asyncio

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestSizeLimit:
    def __init__(self, app: ASGIApp, maximum: int) -> None:
        self.app, self.maximum = app, maximum

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        try:
            size = int(headers.get(b"content-length", b"0"))
            if size < 0:
                raise ValueError()
        except ValueError:
            await JSONResponse(
                {"error": {"code": "invalid_length", "message": "Invalid request length."}},
                status_code=400,
            )(scope, receive, send)
            return
        chunks: list[bytes] = []
        if size <= self.maximum:
            size = 0
            try:
                async with asyncio.timeout(10):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        body = message.get("body", b"")
                        chunks.append(body)
                        size += len(body)
                        if size > self.maximum or not message.get("more_body", False):
                            break
            except TimeoutError:
                await JSONResponse(
                    {"error": {"code": "request_timeout", "message": "Request body timed out."}},
                    status_code=408,
                )(scope, receive, send)
                return
        if size > self.maximum:
            await JSONResponse(
                {"error": {"code": "request_too_large", "message": "Request body is too large."}},
                status_code=413,
            )(scope, receive, send)
            return
        delivered = False

        async def bounded_receive() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, send)
