import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from hitl.shared.persistence.database import Database

APPROVAL_STATUSES = {"pending", "approved", "rejected"}
WORKFLOW_STATUSES = {
    "created",
    "running",
    "waiting_for_approval",
    "completed",
    "rejected",
    "failed",
}


class ApprovalError(RuntimeError):
    """Base error for invalid approval lifecycle operations."""


class ApprovalNotFound(ApprovalError):
    pass


class ApprovalAlreadyDecided(ApprovalError):
    pass


class ProposalMismatch(ApprovalError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ApprovalService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.database.initialize()

    def create_workflow(
        self,
        request_data: dict[str, Any],
        execution_type: str,
        workflow_id: str | None = None,
    ) -> dict[str, Any]:
        workflow_id = workflow_id or str(uuid.uuid4())
        timestamp = _now()
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO workflows
                (id, request_data, execution_type, current_phase, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'created', ?, ?)
                """,
                (workflow_id, _json(request_data), execution_type, "receive_request", timestamp, timestamp),
            )
        return self.get_workflow(workflow_id)

    def get_workflow(self, workflow_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
        if row is None:
            raise ApprovalNotFound(f"Workflow not found: {workflow_id}")
        return self._decode_workflow(row)

    def set_workflow_status(
        self,
        workflow_id: str,
        status: str,
        phase: str | None = None,
        outcome: Any = None,
    ) -> dict[str, Any]:
        if status not in WORKFLOW_STATUSES:
            raise ValueError(f"Invalid workflow status: {status}")
        timestamp = _now()
        with self.database.connection() as connection:
            connection.execute(
                """
                UPDATE workflows
                SET status = ?, current_phase = COALESCE(?, current_phase),
                    outcome = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, phase, None if outcome is None else _json(outcome), timestamp, workflow_id),
            )
        return self.get_workflow(workflow_id)

    def create_approval(
        self,
        workflow_id: str,
        checkpoint: str,
        proposal_version: str,
        action_type: str,
        action_payload: dict[str, Any],
        resume_reference: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = _json(action_payload)
        approval_id = str(uuid.uuid4())
        timestamp = _now()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                existing = connection.execute(
                    """
                    SELECT * FROM approvals
                    WHERE workflow_id = ? AND checkpoint = ? AND proposal_version = ?
                    """,
                    (workflow_id, checkpoint, proposal_version),
                ).fetchone()
                if existing is not None:
                    if existing["payload_hash"] != _hash(payload) or existing["action_type"] != action_type:
                        raise ProposalMismatch(
                            "A different action cannot reuse the same checkpoint proposal version"
                        )
                    connection.execute("COMMIT")
                    return self._decode_approval(existing)
                connection.execute(
                    """
                    INSERT INTO approvals
                    (id, workflow_id, checkpoint, proposal_version, action_type,
                     action_payload, payload_hash, resume_reference, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                    """,
                    (
                        approval_id,
                        workflow_id,
                        checkpoint,
                        proposal_version,
                        action_type,
                        payload,
                        _hash(payload),
                        None if resume_reference is None else _json(resume_reference),
                        timestamp,
                    ),
                )
                connection.execute(
                    """
                    UPDATE workflows
                    SET status = 'waiting_for_approval', current_phase = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (checkpoint, timestamp, workflow_id),
                )
                self._audit(
                    connection,
                    workflow_id,
                    approval_id,
                    "approval_created",
                    {"checkpoint": checkpoint, "proposal_version": proposal_version},
                    timestamp,
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        return self.get_approval(approval_id)

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM approvals"
        parameters: tuple[str, ...] = ()
        if status is not None:
            if status not in APPROVAL_STATUSES:
                raise ValueError(f"Invalid approval status: {status}")
            query += " WHERE status = ?"
            parameters = (status,)
        query += " ORDER BY created_at DESC"
        with self.database.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._decode_approval(row) for row in rows]

    def get_approval(self, approval_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM approvals WHERE id = ?", (approval_id,)
            ).fetchone()
        if row is None:
            raise ApprovalNotFound(f"Approval not found: {approval_id}")
        return self._decode_approval(row)

    def decide(
        self,
        approval_id: str,
        decision: str,
        reviewer_id: str,
        decision_note: str | None = None,
    ) -> dict[str, Any]:
        if decision not in {"approved", "rejected"}:
            raise ValueError("Decision must be approved or rejected")
        timestamp = _now()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                approval = connection.execute(
                    "SELECT * FROM approvals WHERE id = ?", (approval_id,)
                ).fetchone()
                if approval is None:
                    raise ApprovalNotFound(f"Approval not found: {approval_id}")
                if approval["status"] != "pending":
                    raise ApprovalAlreadyDecided(
                        f"Approval {approval_id} is already {approval['status']}"
                    )
                connection.execute(
                    """
                    UPDATE approvals
                    SET status = ?, reviewer_id = ?, decision_note = ?, decided_at = ?
                    WHERE id = ? AND status = 'pending'
                    """,
                    (decision, reviewer_id, decision_note, timestamp, approval_id),
                )
                if decision == "approved":
                    continuation_id = str(uuid.uuid4())
                    connection.execute(
                        """
                        INSERT INTO continuations
                        (id, approval_id, workflow_id, action_reference, status, created_at)
                        VALUES (?, ?, ?, ?, 'pending', ?)
                        """,
                        (continuation_id, approval_id, approval["workflow_id"], approval_id, timestamp),
                    )
                    workflow_status = "running"
                    event_type = "approval_approved"
                else:
                    continuation_id = None
                    workflow_status = "rejected"
                    event_type = "approval_rejected"
                connection.execute(
                    """
                    UPDATE workflows
                    SET status = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (workflow_status, timestamp, approval["workflow_id"]),
                )
                self._audit(
                    connection,
                    approval["workflow_id"],
                    approval_id,
                    event_type,
                    {"reviewer_id": reviewer_id, "decision": decision},
                    timestamp,
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        result = self.get_approval(approval_id)
        result["continuation_id"] = continuation_id
        return result

    def claim_continuation(
        self,
        approval_id: str,
        proposal_version: str,
        action_payload: dict[str, Any],
    ) -> dict[str, Any]:
        expected_payload = _json(action_payload)
        timestamp = _now()
        with self.database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT a.*, c.id AS continuation_id, c.status AS continuation_status
                    FROM approvals a JOIN continuations c ON c.approval_id = a.id
                    WHERE a.id = ?
                    """,
                    (approval_id,),
                ).fetchone()
                if row is None or row["status"] != "approved":
                    raise ProposalMismatch("Approval is not approved or has no continuation")
                if row["proposal_version"] != proposal_version or row["payload_hash"] != _hash(
                    expected_payload
                ):
                    raise ProposalMismatch("Approved proposal version or payload does not match")
                if row["continuation_status"] != "pending":
                    connection.execute("COMMIT")
                    continuation_id = row["continuation_id"]
                    result = self.get_continuation(continuation_id)
                    result["claimed"] = False
                    return result
                connection.execute(
                    """
                    UPDATE continuations
                    SET status = 'running', attempt_count = attempt_count + 1, started_at = ?
                    WHERE id = ? AND status = 'pending'
                    """,
                    (timestamp, row["continuation_id"]),
                )
                self._audit(
                    connection,
                    row["workflow_id"],
                    approval_id,
                    "execution_attempt",
                    {"continuation_id": row["continuation_id"]},
                    timestamp,
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        result = self.get_continuation(row["continuation_id"])
        result["claimed"] = True
        return result

    def finish_continuation(
        self,
        continuation_id: str,
        result: Any = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        status = "failed" if error else "completed"
        timestamp = _now()
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM continuations WHERE id = ?", (continuation_id,)
            ).fetchone()
            if row is None:
                raise ApprovalNotFound(f"Continuation not found: {continuation_id}")
            connection.execute(
                """
                UPDATE continuations
                SET status = ?, result = ?, error = ?, completed_at = ?
                WHERE id = ?
                """,
                (status, None if result is None else _json(result), error, timestamp, continuation_id),
            )
            workflow_status = "failed" if error else "completed"
            connection.execute(
                "UPDATE workflows SET status = ?, updated_at = ? WHERE id = ?",
                (workflow_status, timestamp, row["workflow_id"]),
            )
            self._audit(
                connection,
                row["workflow_id"],
                row["approval_id"],
                "execution_failure" if error else "execution_completed",
                {"continuation_id": continuation_id, "error": error},
                timestamp,
            )
        return self.get_continuation(continuation_id)

    def get_continuation(self, continuation_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM continuations WHERE id = ?", (continuation_id,)
            ).fetchone()
        if row is None:
            raise ApprovalNotFound(f"Continuation not found: {continuation_id}")
        return self._decode_continuation(row)

    def get_continuation_for_approval(self, approval_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT id FROM continuations WHERE approval_id = ?", (approval_id,)
            ).fetchone()
        if row is None:
            raise ApprovalNotFound(f"Continuation not found for approval: {approval_id}")
        return self.get_continuation(row["id"])

    def list_audit_events(self, workflow_id: str) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM audit_events WHERE workflow_id = ? ORDER BY id", (workflow_id,)
            ).fetchall()
        return [{**dict(row), "details": json.loads(row["details"])} for row in rows]

    def list_continuations(self, status: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM continuations"
        parameters: tuple[str, ...] = ()
        if status is not None:
            if status not in {"pending", "running", "completed", "failed"}:
                raise ValueError(f"Invalid continuation status: {status}")
            query += " WHERE status = ?"
            parameters = (status,)
        query += " ORDER BY created_at"
        with self.database.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._decode_continuation(row) for row in rows]

    def record_simulated_delivery(
        self,
        action_id: str,
        workflow_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        timestamp = _now()
        encoded = _json(payload)
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO simulated_deliveries (action_id, workflow_id, payload, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(action_id) DO NOTHING
                """,
                (action_id, workflow_id, encoded, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM simulated_deliveries WHERE action_id = ?", (action_id,)
            ).fetchone()
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        return result

    @staticmethod
    def _audit(
        connection: Any,
        workflow_id: str,
        approval_id: str | None,
        event_type: str,
        details: dict[str, Any],
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events
            (workflow_id, approval_id, event_type, details, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (workflow_id, approval_id, event_type, _json(details), timestamp),
        )

    @staticmethod
    def _decode_workflow(row: Any) -> dict[str, Any]:
        result = dict(row)
        result["request_data"] = json.loads(result["request_data"])
        result["outcome"] = None if result["outcome"] is None else json.loads(result["outcome"])
        return result

    @staticmethod
    def _decode_approval(row: Any) -> dict[str, Any]:
        result = dict(row)
        result["action_payload"] = json.loads(result["action_payload"])
        result["resume_reference"] = (
            None if result["resume_reference"] is None else json.loads(result["resume_reference"])
        )
        return result

    @staticmethod
    def _decode_continuation(row: Any) -> dict[str, Any]:
        result = dict(row)
        if "result" in result:
            result["result"] = None if result["result"] is None else json.loads(result["result"])
        return result

