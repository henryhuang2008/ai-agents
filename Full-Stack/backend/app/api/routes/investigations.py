import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.tools.common import aware
from app.api.schemas import EventResponse, InvestigationCreate, InvestigationResponse
from app.core.config import get_settings
from app.core.limits import consume_quota
from app.core.logging import request_id_context
from app.core.security import get_current_user, require_csrf
from app.llm.errors import GatewayError
from app.llm.registry import resolve_model
from db.models import (
    Dataset,
    Investigation,
    InvestigationEvent,
    InvestigationMessage,
    MetricSample,
    OutboxEntry,
    Service,
    User,
)
from db.session import get_db

router = APIRouter(prefix="/investigations", tags=["investigations"])


def owned_investigation(db: Session, investigation_id: uuid.UUID, user: User) -> Investigation:
    record = db.scalar(
        select(Investigation).where(
            Investigation.id == investigation_id, Investigation.owner_id == user.id
        )
    )
    if not record:
        raise HTTPException(404, "Investigation not found")
    return record


def create_record(body: InvestigationCreate, user: User, db: Session) -> Investigation:
    settings = get_settings()
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    active = (
        db.scalar(
            select(func.count())
            .select_from(Investigation)
            .where(
                Investigation.owner_id == user.id, Investigation.status.in_(["queued", "running"])
            )
        )
        or 0
    )
    if active >= settings.max_active_investigations:
        raise HTTPException(
            429,
            "Wait for an active investigation to finish before starting another.",
            headers={"Retry-After": "5"},
        )
    consume_quota(db, f"investigate/{user.id}", settings.investigations_per_minute)
    record = Investigation(
        owner_id=user.id, prompt=body.prompt, mode=body.mode, request_id=request_id_context.get()
    )
    if body.mode == "agent":
        scope = body.scope
        assert scope
        dataset = db.get(Dataset, scope.dataset_id)
        service = db.scalar(select(Service).where(Service.name == scope.service))
        if not dataset or not service:
            raise HTTPException(
                422, "Select an available dataset and service; seed the demo data first"
            )
        if not (
            aware(dataset.starts_at)
            <= scope.time_range.start
            < scope.time_range.end
            <= aware(dataset.ends_at)
        ):
            raise HTTPException(422, "The selected time range is outside this dataset")
        if not db.scalar(
            select(MetricSample.id)
            .where(
                MetricSample.dataset_id == dataset.id,
                MetricSample.service_id == service.id,
                MetricSample.environment == scope.environment,
            )
            .limit(1)
        ):
            raise HTTPException(
                422, "This dataset has no telemetry for the selected service/environment"
            )
        settings = get_settings()
        try:
            profile = resolve_model(settings)
        except GatewayError as error:
            raise HTTPException(503, str(error)) from None
        record.dataset_id, record.service_id, record.environment = (
            dataset.id,
            service.id,
            scope.environment,
        )
        record.window_start, record.window_end = scope.time_range.start, scope.time_range.end
        record.provider, record.model, record.provider_endpoint = (
            profile.provider,
            profile.model,
            profile.base_url,
        )
        record.run_limits = {
            "max_steps": settings.agent_max_steps,
            "max_tools": settings.agent_max_tool_calls,
            "run_timeout": settings.agent_run_timeout_seconds,
            "request_timeout": settings.llm_timeout_seconds,
            "max_retries": settings.llm_max_retries,
        }
    db.add(record)
    db.flush()
    db.add(
        InvestigationMessage(
            id=uuid.uuid5(record.id, "message/prompt"),
            investigation_id=record.id,
            message_key="prompt",
            role="user",
            content=record.prompt,
        )
    )
    db.add(
        InvestigationEvent(
            investigation_id=record.id,
            sequence=1,
            type="investigation.queued",
            payload={"message": "Saved and queued for the background worker."},
        )
    )
    db.add(OutboxEntry(investigation_id=record.id))
    return record


@router.post(
    "", response_model=InvestigationResponse, status_code=202, dependencies=[Depends(require_csrf)]
)
def create(
    body: InvestigationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Investigation:
    record = create_record(body, user, db)
    db.commit()
    return record


@router.get("", response_model=list[InvestigationResponse])
def list_investigations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    mode: Literal["foundation", "agent"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Investigation]:
    query = select(Investigation).where(Investigation.owner_id == user.id)
    if mode is not None:
        query = query.where(Investigation.mode == mode)
    return list(
        db.scalars(
            query.order_by(Investigation.created_at.desc(), Investigation.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/{investigation_id}", response_model=InvestigationResponse)
def get_investigation(
    investigation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Investigation:
    return owned_investigation(db, investigation_id, user)


@router.get("/{investigation_id}/events", response_model=list[EventResponse])
def get_events(
    investigation_id: uuid.UUID,
    after: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvestigationEvent]:
    owned_investigation(db, investigation_id, user)
    return list(
        db.scalars(
            select(InvestigationEvent)
            .where(
                InvestigationEvent.investigation_id == investigation_id,
                InvestigationEvent.sequence > after,
            )
            .order_by(InvestigationEvent.sequence)
            .limit(100)
        )
    )
