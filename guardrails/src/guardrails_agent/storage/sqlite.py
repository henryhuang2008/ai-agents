import json
import sqlite3
from pathlib import Path
from typing import Any


class Storage:
    def __init__(self, db_path: str = "runtime/state.sqlite3"):
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS approvals (
                proposal_id TEXT PRIMARY KEY,
                requester_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                canonical_arguments TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                expiry TEXT NOT NULL,
                approved_by TEXT,
                approved INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS actions (
                proposal_id TEXT PRIMARY KEY,
                outcome TEXT NOT NULL
            );
            """
        )

    def close(self) -> None:
        self.connection.close()

    def record_approval(
        self,
        proposal_id: str,
        requester_id: str,
        tenant_id: str,
        canonical_arguments: dict[str, Any],
        policy_version: str,
        expiry: str,
        approved_by: str,
    ) -> None:
        self.connection.execute(
            "INSERT OR REPLACE INTO approvals "
            "(proposal_id, requester_id, tenant_id, canonical_arguments, policy_version, expiry, approved_by, approved) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
            (
                proposal_id,
                requester_id,
                tenant_id,
                json.dumps(canonical_arguments, sort_keys=True),
                policy_version,
                expiry,
                approved_by,
            ),
        )
        self.connection.commit()

    def get_approval(self, proposal_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM approvals WHERE proposal_id=? AND approved=1",
            (proposal_id,),
        ).fetchone()
        return dict(row) if row else None

    def record_action(self, proposal_id: str, outcome: dict[str, Any]) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO actions (proposal_id, outcome) VALUES (?, ?)",
            (proposal_id, json.dumps(outcome, sort_keys=True)),
        )
        self.connection.commit()

    def get_action(self, proposal_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT outcome FROM actions WHERE proposal_id=?",
            (proposal_id,),
        ).fetchone()
        return json.loads(row["outcome"]) if row else None
