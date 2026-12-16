import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from multi_agent_supervisor.contracts import ActionReceipt, ActionRequest


class IdempotencyConflictError(RuntimeError):
    """Raised when an idempotency key is reused with different action data."""


class DuplicateRemedyError(RuntimeError):
    """Raised when an order already has a remedy under a different key."""


class ActionLedger:
    """Transactional SQLite ledger for simulated, at-most-once case remedies."""

    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self._database_path = str(database_path)
        if self._database_path != ":memory:":
            Path(self._database_path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(
            self._database_path,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS action_receipts (
                receipt_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                case_id TEXT NOT NULL,
                order_id TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                receipt_json TEXT NOT NULL,
                UNIQUE (order_id)
            )
            """
        )
        self._lock = threading.RLock()

    def _record(self, action: ActionRequest) -> ActionReceipt:
        payload = json.dumps(
            action.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        )
        payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()

        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                existing = self._connection.execute(
                    """
                    SELECT payload_hash, receipt_json
                    FROM action_receipts WHERE idempotency_key = ?
                    """,
                    (action.idempotency_key,),
                ).fetchone()
                if existing is not None:
                    if existing[0] != payload_hash:
                        raise IdempotencyConflictError(
                            "Idempotency key was already used for a different action."
                        )
                    self._connection.execute("COMMIT")
                    return ActionReceipt.model_validate_json(existing[1])

                prior = self._connection.execute(
                    """
                    SELECT receipt_json FROM action_receipts
                    WHERE order_id = ?
                    """,
                    (action.order_id,),
                ).fetchone()
                if prior is not None:
                    raise DuplicateRemedyError(
                        "A remedy is already recorded for this order."
                    )

                receipt = ActionReceipt(
                    receipt_id=str(uuid4()),
                    action=action,
                    executed_at=datetime.now(UTC),
                )
                self._connection.execute(
                    """
                    INSERT INTO action_receipts
                        (receipt_id, idempotency_key, case_id, order_id, payload_hash, receipt_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        receipt.receipt_id,
                        action.idempotency_key,
                        action.case_id,
                        action.order_id,
                        payload_hash,
                        receipt.model_dump_json(),
                    ),
                )
                self._connection.execute("COMMIT")
                return receipt
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "ActionLedger":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
