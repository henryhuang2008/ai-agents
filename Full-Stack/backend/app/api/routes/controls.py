import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.control import TERMINAL, escalate
from app.agent.store import append_event, fingerprint
from app.agent.tools.common import aware
from app.api.routes.investigations import create_record, owned_investigation
from app.api.schemas import (
    ApprovalDecision,
    EscalateRequest,
    EvidenceResponse,
    FollowUp,
    InvestigationCreate,
    InvestigationResponse,
    InvestigationScope,
    MessageResponse,
)
from app.core.security import get_current_user, require_csrf
from db.models import (
    ActionExecution,
    Approval,
    Escalation,
    EvidenceItem,
    Investigation,
    InvestigationMessage,
    OutboxEntry,
    Service,
    User,
    utcnow,
)
from db.session import get_db

router = APIRouter(prefix="/investigations", tags=["human control"])


def owned_locked(db: Session, run_id: uuid.UUID, user: User) -> Investigation:
    record = db.scalar(
        select(Investigation)
        .where(Investigation.id == run_id, Investigation.owner_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if record is None:
        raise HTTPException(404, "Investigation not found")
    return record


def public_record(row: Any, fields: str) -> dict[str, Any]:
    result: dict[str, Any] = jsonable_encoder({name: getattr(row, name) for name in fields.split()})
    return result


@router.get("/{investigation_id}/messages", response_model=list[MessageResponse])
def messages(
    investigation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvestigationMessage]:
    owned_investigation(db, investigation_id, user)
    return list(
        db.scalars(
            select(InvestigationMessage)
            .where(InvestigationMessage.investigation_id == investigation_id)
            .order_by(InvestigationMessage.created_at, InvestigationMessage.id)
            .limit(100)
        )
    )


@router.get("/{investigation_id}/evidence", response_model=list[EvidenceResponse])
def evidence(
    investigation_id: uuid.UUID,
    reference: str | None = Query(default=None, max_length=350),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EvidenceItem]:
    owned_investigation(db, investigation_id, user)
    query = select(EvidenceItem).where(EvidenceItem.investigation_id == investigation_id)
    if reference:
        query = query.where(EvidenceItem.evidence_ref == reference)
    return list(
        db.scalars(
            query.order_by(EvidenceItem.source_type, EvidenceItem.id).offset(offset).limit(limit)
        )
    )


@router.get("/{investigation_id}/controls")
def controls(
    investigation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owned_investigation(db, investigation_id, user)
    return {
        "approvals": [
            public_record(
                row,
                "id proposal_hash action parameters evidence_refs "
                "description status decision_note decided_at",
            )
            for row in db.scalars(
                select(Approval)
                .where(Approval.investigation_id == investigation_id)
                .order_by(Approval.created_at)
            )
        ],
        "actions": [
            public_record(row, "id approval_id parameters result verification created_at")
            for row in db.scalars(
                select(ActionExecution)
                .where(ActionExecution.investigation_id == investigation_id)
                .order_by(ActionExecution.created_at)
            )
        ],
        "escalations": [
            public_record(row, "id reason suggested_team evidence_refs created_at")
            for row in db.scalars(
                select(Escalation).where(Escalation.investigation_id == investigation_id)
            )
        ],
    }


@router.post("/{investigation_id}/approvals/{approval_id}", dependencies=[Depends(require_csrf)])
def decide(
    investigation_id: uuid.UUID,
    approval_id: uuid.UUID,
    body: ApprovalDecision,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = owned_locked(db, investigation_id, user)
    approval = db.get(Approval, approval_id)
    if approval is None or approval.investigation_id != row.id:
        raise HTTPException(404, "Approval not found")
    expected = fingerprint(
        {
            "action": approval.action,
            "parameters": approval.parameters,
            "evidence_refs": sorted(approval.evidence_refs),
        }
    )
    if approval.proposal_hash != body.proposal_hash or expected != body.proposal_hash:
        raise HTTPException(
            409, "This proposal changed. Refresh and review its current parameters."
        )
    target = "approved" if body.decision == "approve" else "rejected"
    if approval.status == target and approval.decided_by == user.id:
        return {"status": target}
    if approval.status != "pending" or row.status != "awaiting_approval":
        raise HTTPException(409, "This proposal is no longer awaiting a decision")
    approval.status, approval.decided_by = target, user.id
    approval.decided_at, approval.decision_note = utcnow(), body.note.strip() or None
    # Human wait time does not consume the resumed action/verification budget.
    row.status, row.deadline_at, row.updated_at = "queued", None, utcnow()
    entry = db.scalar(select(OutboxEntry).where(OutboxEntry.investigation_id == row.id))
    if entry:
        entry.published_at = None
    else:
        db.add(OutboxEntry(investigation_id=row.id))
    append_event(
        db,
        row.id,
        f"decision/{approval.id}",
        "approval.decided",
        {
            "message": f"Simulated rollback {target}. Workflow queued to resume.",
            "approval_id": str(approval.id),
            "decision": target,
            "actor_id": str(user.id),
        },
    )
    db.commit()
    return {"status": target}


@router.post(
    "/{investigation_id}/cancel",
    response_model=InvestigationResponse,
    dependencies=[Depends(require_csrf)],
)
def cancel(
    investigation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Investigation:
    row = owned_locked(db, investigation_id, user)
    if row.status == "cancelled":
        return row
    if row.status in TERMINAL:
        raise HTTPException(409, "This investigation has already finished")
    executed = db.scalar(
        select(ActionExecution.id).where(ActionExecution.investigation_id == row.id)
    )
    row.status, row.updated_at = "cancelled", utcnow()
    row.result = (
        "Cancelled after a simulated action was recorded. The saved action was not undone."
        if executed
        else "Cancelled. No recovery action was executed."
    )
    for approval in db.scalars(
        select(Approval).where(
            Approval.investigation_id == row.id, Approval.status.in_(["pending", "approved"])
        )
    ):
        approval.status = "cancelled"
    for message in db.scalars(
        select(InvestigationMessage).where(
            InvestigationMessage.investigation_id == row.id,
            InvestigationMessage.status == "streaming",
        )
    ):
        message.status = "interrupted"
    append_event(
        db,
        row.id,
        "control/cancelled",
        "investigation.cancelled",
        {
            "message": row.result,
            "actor_id": str(user.id),
            "action_already_recorded": bool(executed),
        },
    )
    db.commit()
    return row


@router.post("/{investigation_id}/escalate", dependencies=[Depends(require_csrf)])
def manual_escalation(
    investigation_id: uuid.UUID,
    body: EscalateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = owned_locked(db, investigation_id, user)
    if row.status not in TERMINAL:
        raise HTTPException(
            409, "Finish or cancel this investigation before creating a manual escalation"
        )
    refs = list(
        db.scalars(
            select(EvidenceItem.evidence_ref)
            .where(EvidenceItem.investigation_id == row.id)
            .limit(20)
        )
    )
    original_status = row.status
    escalate(db, row, body.reason.strip(), refs)
    # Manual escalation preserves a cancelled/failed/completed terminal outcome.
    row.status = original_status
    append_event(
        db,
        row.id,
        "control/manual-escalation",
        "escalation.requested",
        {"message": "Manual escalation saved in this workspace.", "actor_id": str(user.id)},
    )
    db.commit()
    return {"status": "saved"}


def new_related_run(db: Session, row: Investigation, user: User, prompt: str) -> Investigation:
    service = db.get(Service, row.service_id) if row.service_id else None
    scope = None
    if row.mode == "agent":
        assert row.window_start and row.window_end
        scope = InvestigationScope.model_validate(
            {
                "dataset_id": row.dataset_id,
                "service": service.name if service else None,
                "environment": row.environment,
                "time_range": {"start": aware(row.window_start), "end": aware(row.window_end)},
            }
        )
    # Reuse normal validation, model configuration and atomic outbox creation.
    result = create_record(InvestigationCreate(prompt=prompt, mode=row.mode, scope=scope), user, db)
    result.parent_id = row.id
    append_event(
        db,
        result.id,
        "related/created",
        "investigation.related",
        {
            "message": "Started a new investigation linked to the previous report.",
            "parent_id": str(row.id),
        },
    )
    db.commit()
    return result


@router.post(
    "/{investigation_id}/retry",
    response_model=InvestigationResponse,
    status_code=202,
    dependencies=[Depends(require_csrf)],
)
def retry(
    investigation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Investigation:
    row = owned_locked(db, investigation_id, user)
    if row.status != "failed":
        raise HTTPException(409, "Only failed investigations can be retried")
    return new_related_run(db, row, user, row.prompt)


@router.post(
    "/{investigation_id}/messages",
    response_model=InvestigationResponse,
    status_code=202,
    dependencies=[Depends(require_csrf)],
)
def follow_up(
    investigation_id: uuid.UUID,
    body: FollowUp,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Investigation:
    row = owned_locked(db, investigation_id, user)
    if row.status not in TERMINAL:
        raise HTTPException(409, "Wait for this investigation to finish before asking a follow-up")
    context = (row.report or {}).get("diagnosis", row.prompt)[:1500]
    return new_related_run(
        db,
        row,
        user,
        f"Follow-up question: {body.content.strip()}\n"
        f"Previous finding (verify against evidence): {context}",
    )
