import logging
import uuid
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.agent.runner import execute_agent
from app.agent.store import append_event
from app.core.config import get_settings
from app.workers.celery_app import celery_app
from db.models import (
    Investigation,
    InvestigationMessage,
    OutboxEntry,
    utcnow,
)
from db.session import SessionLocal

logger = logging.getLogger(__name__)
STUB_RESULT = (
    "The background worker received your investigation and saved this result to PostgreSQL. "
    "This is the Stage 1 connectivity check, not an AI diagnosis. "
    "No deployment, log, or metric evidence has been queried and no recovery action has run. "
    "Choose AI investigation to analyze the seeded incident evidence."
)


def execute_stub(db: Session, investigation_id: uuid.UUID) -> bool:
    # One short transaction owns and completes this deterministic stub. If it crashes,
    # the claim and events roll back together; redelivery can safely try again.
    claimed = db.scalar(
        update(Investigation)
        .where(
            Investigation.id == investigation_id,
            Investigation.status == "queued",
            Investigation.mode == "foundation",
        )
        .values(status="running", updated_at=utcnow())
        .returning(Investigation.id)
    )
    if claimed is None:
        return False
    append_event(
        db,
        investigation_id,
        "stub/started",
        "investigation.started",
        {"message": "Background worker received the investigation."},
    )
    db.execute(
        update(Investigation)
        .where(Investigation.id == investigation_id)
        .values(status="completed", result=STUB_RESULT, updated_at=utcnow())
    )
    db.add(
        InvestigationMessage(
            investigation_id=investigation_id,
            message_key="report",
            role="assistant",
            content=STUB_RESULT,
            status="complete",
        )
    )
    append_event(
        db,
        investigation_id,
        "stub/completed",
        "investigation.completed",
        {"message": "Foundation check complete. Result persisted.", "mode": "stub"},
    )
    return True


@celery_app.task(name="incident.run_stub", soft_time_limit=20, time_limit=30)  # type: ignore[untyped-decorator]
def run_stub(investigation_id: str) -> None:
    with SessionLocal.begin() as db:
        executed = execute_stub(db, uuid.UUID(investigation_id))
    logger.info("stub_finished investigation_id=%s executed=%s", investigation_id, executed)


@celery_app.task(name="incident.dispatch_outbox")  # type: ignore[untyped-decorator]
def dispatch_outbox() -> None:
    with SessionLocal.begin() as db:
        entries = list(
            db.scalars(
                select(OutboxEntry)
                .join(Investigation, Investigation.id == OutboxEntry.investigation_id)
                .where(
                    Investigation.status.in_(["queued", "running"]),
                    or_(
                        OutboxEntry.published_at.is_(None),
                        OutboxEntry.published_at < utcnow() - timedelta(seconds=45),
                    ),
                )
                .order_by(OutboxEntry.created_at)
                .limit(50)
                .with_for_update(skip_locked=True, of=OutboxEntry)
            )
        )
        for entry in entries:
            investigation = db.get(Investigation, entry.investigation_id)
            task = run_agent if investigation and investigation.mode == "agent" else run_stub
            task.apply_async(args=[str(entry.investigation_id)], task_id=str(entry.id))
            entry.published_at = utcnow()


@celery_app.task(
    name="incident.run_agent",
    soft_time_limit=630,
    time_limit=650,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)  # type: ignore[untyped-decorator]
def run_agent(investigation_id: str) -> None:
    execute_agent(SessionLocal, uuid.UUID(investigation_id), get_settings())
