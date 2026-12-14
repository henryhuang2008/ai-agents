"""Opt-in live investigation check through the API, or direct graph tracing verification."""

import argparse
import json
import time
from typing import Any

import httpx
from sqlalchemy import select

from app.agent.runner import execute_agent
from app.agent.store import append_event
from app.core.config import Settings, get_settings
from app.llm.errors import GatewayError
from app.llm.registry import resolve_model
from db.models import Investigation, User
from db.seeding import SCENARIOS, dataset_id, service_id
from db.session import SessionLocal
from tests.live.trace_verification import TraceVerifier

WINDOW = {"start": "2026-12-04T05:55:00Z", "end": "2026-12-04T06:15:00Z"}


def check_report(record: dict[str, Any], slug: str) -> None:
    assert record["status"] in {"completed", "awaiting_approval", "escalated"}, (
        f"Investigation failed: {record.get('error_code')}"
    )
    report = record["report"]
    assert report and report["findings"]
    if slug == "insufficient-evidence":
        assert report["outcome"] == "insufficient_evidence"
        assert report["recommendation"]["action"] == "escalate"
    if slug == "faulty-deployment":
        assert report["outcome"] == "diagnosed"
        assert any(word in report["diagnosis"].lower() for word in ("pool", "connection"))
    print(
        json.dumps(
            {
                "status": "passed",
                "investigation_id": record["id"],
                "outcome": report["outcome"],
                "findings": len(report["findings"]),
                "recommendation": report["recommendation"]["action"],
            }
        ),
        flush=True,
    )


def direct_run(settings: Settings, slug: str, trace: bool) -> None:
    if trace and not settings.langsmith_api_key.get_secret_value().strip():
        raise GatewayError(
            "missing_trace_key", "Set LANGSMITH_API_KEY before requesting trace verification."
        )
    settings = settings.model_copy(
        update={"langsmith_tracing": trace or settings.langsmith_tracing}
    )
    profile = resolve_model(settings)
    from app.data.contracts import TimeRange

    window = TimeRange.model_validate(WINDOW)
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == settings.demo_email))
        assert user, "Create the demo account first"
        row = Investigation(
            owner_id=user.id,
            prompt="Investigate checkout failures. Cite evidence and state uncertainty.",
            mode="agent",
            dataset_id=dataset_id(slug),
            service_id=service_id("checkout-api"),
            environment="production",
            window_start=window.start,
            window_end=window.end,
            provider=profile.provider,
            model=profile.model,
            provider_endpoint=profile.base_url,
            run_limits={
                "max_steps": settings.agent_max_steps,
                "max_tools": settings.agent_max_tool_calls,
                "run_timeout": settings.agent_run_timeout_seconds,
                "request_timeout": settings.llm_timeout_seconds,
                "max_retries": settings.llm_max_retries,
            },
        )
        db.add(row)
        db.flush()
        identifier = row.id
        append_event(
            db,
            identifier,
            "direct/queued",
            "investigation.queued",
            {"message": "Live graph verification queued."},
        )
    # Deliberately no outbox entry: this operator check owns synchronous execution.
    verifier = TraceVerifier(settings) if trace else None
    options = {"trace_client_factory": verifier.client_factory} if verifier else {}
    execute_agent(SessionLocal, identifier, settings, **options)
    with SessionLocal() as db:
        record = db.get(Investigation, identifier)
        assert record
        check_report(
            {
                "id": str(record.id),
                "status": record.status,
                "report": record.report,
                "error_code": record.error_code,
            },
            slug,
        )
        if trace:
            assert record.trace_id
            assert verifier
            result = verifier.verify()
            assert result["trace_id"] == str(record.trace_id)
            print(json.dumps(result), flush=True)


def api_run(settings: Settings, slug: str) -> None:
    with httpx.Client(
        base_url="http://127.0.0.1:8000", timeout=10, headers={"Origin": settings.frontend_origin}
    ) as client:
        login = client.post(
            "/api/auth/login",
            json={
                "email": settings.demo_email,
                "password": settings.demo_password.get_secret_value(),
            },
        )
        login.raise_for_status()
        client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        created = client.post(
            "/api/investigations",
            json={
                "prompt": "Investigate checkout errors. Cite evidence and propose the next step.",
                "mode": "agent",
                "scope": {
                    "dataset_id": str(dataset_id(slug)),
                    "service": "checkout-api",
                    "environment": "production",
                    "time_range": WINDOW,
                },
            },
        )
        created.raise_for_status()
        identifier = created.json()["id"]
        print(f"Queued live investigation {identifier}", flush=True)
        deadline = time.monotonic() + settings.agent_run_timeout_seconds + 30
        while time.monotonic() < deadline:
            response = client.get(f"/api/investigations/{identifier}")
            response.raise_for_status()
            record = response.json()
            if record["status"] in {
                "completed",
                "failed",
                "awaiting_approval",
                "escalated",
                "cancelled",
            }:
                check_report(record, slug)
                client.post("/api/auth/logout").raise_for_status()
                return
            time.sleep(2)
    raise TimeoutError("Live investigation did not finish within its configured budget")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Live DeepSeek investigation check; creates one saved report"
    )
    parser.add_argument("--scenario", choices=SCENARIOS, default="faulty-deployment")
    parser.add_argument(
        "--direct", action="store_true", help="Run the graph directly against PostgreSQL"
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Enable metadata-only tracing for this direct check only",
    )
    args = parser.parse_args()
    if args.trace and not args.direct:
        parser.error(
            "--trace requires --direct; the API worker follows its own tracing configuration"
        )
    settings = get_settings()
    if settings.app_env != "development":
        parser.error("Live demo checks require APP_ENV=development")
    try:
        if args.direct:
            direct_run(settings, args.scenario, args.trace)
        else:
            api_run(settings, args.scenario)
    except GatewayError as error:
        print(json.dumps({"status": "failed", "code": error.code, "message": str(error)}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
