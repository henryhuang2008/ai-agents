import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from app.api.routes import agent, auth, controls, health, investigations, streaming
from app.core.config import get_settings
from app.core.logging import configure_logging, request_id_context
from app.core.request_limits import RequestSizeLimit

configure_logging()
logger = logging.getLogger("incident.api")
settings = get_settings()
app = FastAPI(title="Incident Assistant API", version="0.1.0")
app.add_middleware(RequestSizeLimit, maximum=settings.max_request_bytes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    context_token = request_id_context.set(request_id)
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error("request_failed request_id=%s error_type=%s", request_id, type(exc).__name__)
        response = JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Something went wrong. Try again.",
                    "request_id": request_id,
                }
            },
        )
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    logger.info(
        "request_complete request_id=%s method=%s status=%s duration_ms=%.1f",
        request_id,
        request.method,
        response.status_code,
        (time.monotonic() - started) * 1000,
    )
    request_id_context.reset(context_token)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": {
                "code": f"http_{exc.status_code}",
                "message": str(exc.detail),
                "request_id": getattr(request.state, "request_id", None),
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Check the submitted fields.",
                "fields": [
                    {"field": ".".join(str(x) for x in e["loc"]), "message": e["msg"]}
                    for e in exc.errors()
                ],
                "request_id": getattr(request.state, "request_id", None),
            }
        },
    )


for router in (
    auth.router,
    investigations.router,
    health.router,
    agent.router,
    streaming.router,
    controls.router,
):
    app.include_router(router, prefix="/api")
