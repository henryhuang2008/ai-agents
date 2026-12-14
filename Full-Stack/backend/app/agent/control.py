"""Durable human control. All recovery effects are confined to saved simulation records."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.state import AgentReport
from app.agent.store import RunCancelled, RunStore, append_event, fingerprint
from app.llm.errors import GatewayError
from db.models import (
    ActionExecution,
    Approval,
    Escalation,
    Investigation,
    InvestigationMessage,
    Service,
    utcnow,
)

TERMINAL = {"completed", "escalated", "failed", "cancelled"}


def locked_run(db: Session, run_id: uuid.UUID) -> Investigation:
    row = db.scalar(select(Investigation).where(Investigation.id == run_id).with_for_update())
    if row is None or row.status == "cancelled":
        raise RunCancelled()
    return row


def save_report(store: RunStore, document: AgentReport) -> None:
    store.guard()
    with store.factory.begin() as db:
        row = locked_run(db, store.scope.run_id)
        row.report, row.result, row.updated_at = (
            document.model_dump(mode="json"),
            document.display(),
            utcnow(),
        )
        identifier = uuid.uuid5(row.id, "message/report")
        message = db.scalar(
            select(InvestigationMessage).where(
                InvestigationMessage.investigation_id == row.id,
                InvestigationMessage.message_key == "report",
            )
        )
        if message is None:
            message = InvestigationMessage(
                id=identifier,
                investigation_id=row.id,
                message_key="report",
                role="assistant",
                content="",
            )
            db.add(message)
        message.content, message.status = document.diagnosis, "complete"
        append_event(
            db,
            row.id,
            "report/ready",
            "report.ready",
            {"message": "Report validated. Review the findings and supporting evidence."},
        )
        for index, finding in enumerate(document.findings):
            append_event(
                db,
                row.id,
                f"finding/{index}",
                "finding.available",
                {"message": finding.summary, "evidence_refs": finding.evidence_refs},
            )


def proposal(store: RunStore, document: AgentReport) -> Approval:
    refs = document.recommendation.evidence_refs
    evidence = store.evidence()
    deployments = [
        evidence[ref].snapshot
        for ref in refs
        if ref in evidence and evidence[ref].source_type == "deployment"
    ]
    eligible = [
        item
        for item in deployments
        if item.get("status") == "succeeded" and item.get("previous_version")
    ]
    if len(eligible) != 1:
        raise GatewayError("ambiguous_action", "A rollback proposal must identify one deployment.")
    deployment = eligible[0]
    parameters = {
        "simulation": True,
        "dataset_id": str(store.scope.dataset_id),
        "service": store.scope.service,
        "environment": store.scope.environment,
        "deployment_id": deployment["id"],
        "from_version": deployment["version"],
        "target_version": deployment["previous_version"],
    }
    digest = fingerprint(
        {"action": "simulated_rollback", "parameters": parameters, "evidence_refs": sorted(refs)}
    )
    with store.factory.begin() as db:
        row = locked_run(db, store.scope.run_id)
        existing = db.scalar(
            select(Approval).where(
                Approval.investigation_id == row.id, Approval.proposal_hash == digest
            )
        )
        if existing:
            return existing
        # A changed proposal never inherits an earlier approval.
        for previous in db.scalars(select(Approval).where(Approval.investigation_id == row.id)):
            previous.status = "superseded"
        approval = Approval(
            id=uuid.uuid5(row.id, digest),
            investigation_id=row.id,
            proposal_hash=digest,
            parameters=parameters,
            evidence_refs=refs,
            description=document.recommendation.description,
            status="pending",
        )
        db.add(approval)
        row.status, row.updated_at = "awaiting_approval", utcnow()
        append_event(
            db,
            row.id,
            f"proposal/{digest}",
            "approval.requested",
            {
                "message": "Simulated rollback proposed. Your approval is required.",
                "approval_id": str(approval.id),
                "proposal_hash": digest,
            },
        )
        return approval


def escalate(db: Session, row: Investigation, reason: str, refs: list[str]) -> None:
    existing = db.scalar(select(Escalation).where(Escalation.investigation_id == row.id))
    if existing is None:
        service = db.get(Service, row.service_id) if row.service_id else None
        db.add(
            Escalation(
                investigation_id=row.id,
                reason=reason,
                suggested_team=service.owner_team if service else "Service owner",
                evidence_refs=refs,
            )
        )
        append_event(
            db,
            row.id,
            "control/escalated",
            "investigation.escalated",
            {"message": "Escalation saved in this workspace. No notification was sent."},
        )
    # The runner commits the terminal status only after the graph checkpoint is saved.
    row.updated_at = utcnow()


def execute_simulation(store: RunStore, approval_id: str) -> dict[str, Any]:
    store.guard()
    with store.factory.begin() as db:
        row = locked_run(db, store.scope.run_id)
        approval = db.get(Approval, uuid.UUID(approval_id))
        if (
            approval is None
            or approval.investigation_id != row.id
            or approval.status != "approved"
            or approval.decided_by != row.owner_id
        ):
            raise GatewayError("approval_required", "The current proposal has not been approved.")
        expected = fingerprint(
            {
                "action": approval.action,
                "parameters": approval.parameters,
                "evidence_refs": sorted(approval.evidence_refs),
            }
        )
        if expected != approval.proposal_hash:
            raise GatewayError("stale_approval", "The proposal changed and needs fresh approval.")
        previous = db.scalar(
            select(ActionExecution).where(ActionExecution.approval_id == approval.id)
        )
        if previous:
            return previous.result
        result = {
            "simulation": True,
            "status": "succeeded",
            "message": "Simulated rollback recorded. No infrastructure was changed.",
            "target_version": approval.parameters["target_version"],
        }
        db.add(
            ActionExecution(
                id=uuid.uuid5(approval.id, "execution"),
                investigation_id=row.id,
                approval_id=approval.id,
                proposal_hash=approval.proposal_hash,
                parameters=approval.parameters,
                result=result,
            )
        )
        append_event(
            db,
            row.id,
            f"action/{approval.id}",
            "action.simulated",
            {"message": result["message"], "approval_id": str(approval.id)},
        )
        return result


def verify_simulation(store: RunStore, approval_id: str) -> dict[str, Any]:
    store.guard()
    with store.factory.begin() as db:
        row = locked_run(db, store.scope.run_id)
        execution = db.scalar(
            select(ActionExecution).where(
                ActionExecution.approval_id == uuid.UUID(approval_id),
                ActionExecution.investigation_id == row.id,
            )
        )
        if execution is None:
            raise GatewayError("missing_action", "There is no simulated action to verify.")
        if execution.verification:
            return execution.verification
        # Generated demo measurements are separate from observed telemetry and evidence.
        verification = {
            "simulation": True,
            "status": "passed",
            "message": "Simulated recovery checks passed; these are generated demo measurements.",
            "measurements": {
                "http_error_ratio": {"value": 0.001, "unit": "ratio"},
                "http_request_duration_p95": {"value": 180, "unit": "ms"},
            },
        }
        execution.verification = verification
        append_event(
            db,
            row.id,
            f"verification/{execution.id}",
            "action.verified",
            {"message": verification["message"], "simulation": True},
        )
        return verification
