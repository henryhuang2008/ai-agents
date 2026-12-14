"""Opt-in browser fixtures against the local stack, with no external API calls.

Excluded from runtime Docker images. Initial graph execution has no outbox entry;
the real API/worker resumes its checkpoint after the browser's decision.
"""

import argparse
import json

from pydantic import SecretStr
from sqlalchemy import select

from app.agent.runner import execute_agent
from app.agent.store import append_event
from app.core.config import get_settings
from app.data.contracts import TimeRange
from db.models import Investigation, InvestigationMessage, User
from db.seeding import dataset_id, service_id
from db.session import SessionLocal
from tests.test_agent import WINDOW, FixtureProvider


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--outcome", choices=["rollback", "insufficient", "failed"], default="rollback"
    )
    parser.add_argument(
        "--wait", action="store_true", help="Wait for stdin before streaming a fixture"
    )
    args = parser.parse_args()
    settings = get_settings()
    if settings.app_env != "development":
        raise SystemExit("Browser fixtures require APP_ENV=development")
    settings = settings.model_copy(
        update={
            "deepseek_api_key": SecretStr("fixture-only-no-provider-calls"),
            "langsmith_tracing": False,
        }
    )
    window = TimeRange.model_validate(WINDOW)
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == settings.demo_email))
        assert user, "Bootstrap the demo account first"
        row = Investigation(
            owner_id=user.id,
            prompt="Browser fixture: investigate the checkout service using saved evidence.",
            mode="agent",
            dataset_id=dataset_id(
                "insufficient-evidence" if args.outcome == "insufficient" else "faulty-deployment"
            ),
            service_id=service_id("checkout-api"),
            environment="production",
            window_start=window.start,
            window_end=window.end,
            provider="deepseek",
            model="deepseek/deepseek-chat",
            provider_endpoint=settings.deepseek_base_url,
            run_limits={
                "max_steps": 12,
                "max_tools": 20,
                "run_timeout": 300,
                "request_timeout": 60,
                "max_retries": 2,
            },
        )
        db.add(row)
        db.flush()
        identifier = row.id
        db.add(
            InvestigationMessage(
                investigation_id=identifier, message_key="prompt", role="user", content=row.prompt
            )
        )
        append_event(
            db,
            identifier,
            "fixture/queued",
            "investigation.queued",
            {"message": "Browser fixture queued; model responses are deterministic."},
        )
    if args.wait:
        print(json.dumps({"id": str(identifier)}), flush=True)
        if input().strip() != "run":
            raise SystemExit("Expected the fixture start command")
    provider = FixtureProvider(
        bad_citation=args.outcome == "failed",
        recommendation="propose_rollback" if args.outcome == "rollback" else "escalate",
        delay=0.16 if args.wait else 0.0,
    )
    execute_agent(SessionLocal, identifier, settings, transport=provider)
    print(json.dumps({"id": str(identifier)}))


if __name__ == "__main__":
    main()
