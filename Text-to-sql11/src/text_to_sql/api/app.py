"""Local authenticated API for Olist reporting and catalog operations."""

import hmac
import logging
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from llama_index.core.bridge.pydantic import BaseModel, ConfigDict, Field

from text_to_sql.catalog.refresh import refresh_catalog
from text_to_sql.catalog.snapshot import read_snapshot
from text_to_sql.grounding.__main__ import get_grounder
from text_to_sql.workflow import RecoveryLimits, run_query

from .audit import AuditLog

logger = logging.getLogger(__name__)
HTTP_STATUS = {
    "denied": 403, "busy": 429, "budget_exhausted": 429, "timeout": 504,
    "index_unavailable": 503, "catalog_stale": 503, "infrastructure_failure": 503,
    "provider_failure": 502, "execution_failure": 502, "repair_exhausted": 422,
}


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4096)
    include_sql: bool = False


class ClarificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    clarification_id: str = Field(min_length=16, max_length=80)
    answer: str = Field(min_length=1, max_length=2000)
    include_sql: bool = False


def create_app(root=None, *, tokens=None, catalog_only=None, refresh_interval=None):
    root = Path(root or Path.cwd())
    load_dotenv(root / ".env")
    tokens = tokens if tokens is not None else {
        role: os.environ[name].strip()
        for role, name in (("sales", "TEXTSQL_SALES_TOKEN"), ("delivery", "TEXTSQL_DELIVERY_TOKEN"),
                           ("admin", "TEXTSQL_ADMIN_TOKEN"))
        if os.environ.get(name, "").strip()
    }
    if (not tokens or not set(tokens) <= {"sales", "delivery", "admin"}
            or any(len(value) < 24 for value in tokens.values())
            or len(set(tokens.values())) != len(tokens)):
        raise ValueError("Configure distinct API tokens of at least 24 characters for the enabled roles.")
    if catalog_only is None:
        catalog_only = os.environ.get("TEXTSQL_CATALOG_ONLY", "0") == "1"
    if refresh_interval is None:
        refresh_interval = int(os.environ.get("TEXTSQL_REFRESH_SECONDS", "300"))
    if refresh_interval != 0 and not 5 <= refresh_interval <= 86400:
        raise ValueError("Use a refresh interval of 5 to 86400 seconds, or zero to disable periodic refresh.")
    recovery = RecoveryLimits(repairs=int(os.environ.get("TEXTSQL_MAX_REPAIRS", "1")))
    audit_days = int(os.environ.get("TEXTSQL_AUDIT_DAYS", "7"))
    if not 1 <= audit_days <= 90:
        raise ValueError("Configure audit retention between 1 and 90 days.")
    audit = AuditLog(root / "reports" / "api-audit.sqlite3", audit_days)
    pending = {}
    pending_lock = Lock()
    refresh_state = {"status": "idle"}

    def principal(request: Request):
        header = request.headers.get("Authorization", "")
        scheme, _, secret = header.partition(" ")
        if scheme.lower() == "bearer" and secret:
            for role, expected in tokens.items():
                if hmac.compare_digest(secret.encode(), expected.encode()):
                    return role
        raise HTTPException(401, detail="Invalid API credential.", headers={"WWW-Authenticate": "Bearer"})

    def require(role, allowed):
        if role not in allowed:
            raise HTTPException(403, detail="This API identity cannot perform that operation.")

    def perform_refresh():
        try:
            indexer = None if catalog_only else get_grounder(root)
            result = refresh_catalog(root, index_builder=indexer)
        except Exception:
            refresh_state["status"] = "failed"
            logger.warning("Schema refresh failed")
            return {"status": "infrastructure_failure", "message": "Catalog refresh failed."}
        refresh_state["status"] = "ready"
        return {"status": "success", "version": result["version"], "indexes": result["indexes"]}

    @asynccontextmanager
    async def lifespan(app):
        stop = Event()

        def refresh_loop():
            while not stop.wait(refresh_interval):
                response = perform_refresh()
                record(uuid4().hex, "service", "periodic_refresh", response)

        worker = None
        if refresh_interval:
            worker = Thread(target=refresh_loop, name="catalog-refresh", daemon=True)
            worker.start()
        try:
            yield
        finally:
            stop.set()
            if worker:
                worker.join(timeout=1)

    app = FastAPI(title="Olist text-to-SQL", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return JSONResponse({"status": "invalid_request", "message": "The request fields are invalid."}, status_code=422)

    def record(request_id, role, action, result):
        try:
            audit.record(request_id, role, action, result)
        except (sqlite3.Error, OSError):
            logger.error("Audit write failed for request %s", request_id)

    def respond(role, question, include_sql, clarification=None):
        request_id = uuid4().hex
        action = "clarification" if clarification is not None else "query"
        try:
            result = run_query(question, role, root=root, catalog_only=catalog_only,
                               limits=recovery, clarification=clarification)
        except ValueError:
            result = {"status": "invalid_request", "message": "The question exceeds the supported input length."}
        except Exception:
            logger.error("Query failed for request %s", request_id)
            result = {"status": "internal_failure", "message": "The query could not be processed."}
        if result["status"] == "clarification":
            with pending_lock:
                now = monotonic()
                for key in list(pending):
                    if pending[key][3] <= now:
                        del pending[key]
                if len(pending) >= 256:
                    pending.pop(next(iter(pending)))
                key = secrets.token_urlsafe(24)
                original = question if clarification is None else f"{question}\nPrior clarification: {clarification}"
                pending[key] = (role, original, result["message"], now + 600)
            result["clarification_id"] = key
        record(request_id, role, action, result)
        result.pop("trace", None)
        if not include_sql:
            result.pop("sql", None)
        return JSONResponse({**result, "request_id": request_id}, status_code=HTTP_STATUS.get(
            result["status"], {"invalid_request": 422, "internal_failure": 500}.get(result["status"], 200)
        ))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/catalog/status")
    def freshness(role: str = Depends(principal)):
        try:
            current = read_snapshot(root / "data" / "catalog")
        except (OSError, ValueError, KeyError):
            return {"status": "unavailable", "refresh_status": refresh_state["status"]}
        checked = datetime.fromisoformat(current["checked_at"])
        seconds = max(0, int((datetime.now(timezone.utc) - checked).total_seconds()))
        return {
            "status": "stale" if refresh_interval and seconds > refresh_interval * 2 else "ready",
            "version": current["version"], "catalog_age_seconds": seconds,
            "refresh_status": refresh_state["status"], "refresh_interval_seconds": refresh_interval,
        }

    @app.post("/query")
    def query(body: QueryRequest, role: str = Depends(principal)):
        require(role, {"sales", "delivery"})
        return respond(role, body.question, body.include_sql)

    @app.post("/clarifications")
    def clarify(body: ClarificationRequest, role: str = Depends(principal)):
        require(role, {"sales", "delivery"})
        with pending_lock:
            previous = pending.get(body.clarification_id)
            if previous is None or previous[0] != role or previous[3] <= monotonic():
                raise HTTPException(404, detail="The clarification has expired or is unavailable.")
            del pending[body.clarification_id]
        return respond(role, previous[1], body.include_sql, body.answer)

    @app.post("/catalog/refresh")
    def refresh(role: str = Depends(principal)):
        require(role, {"admin"})
        result = perform_refresh()
        request_id = uuid4().hex
        record(request_id, role, "manual_refresh", result)
        return JSONResponse({**result, "request_id": request_id}, status_code=HTTP_STATUS.get(result["status"], 200))

    @app.get("/metrics")
    def metrics(role: str = Depends(principal)):
        require(role, {"admin"})
        try:
            return {"events": audit.counts()}
        except sqlite3.Error:
            raise HTTPException(503, detail="Audit metrics are unavailable.") from None

    return app
