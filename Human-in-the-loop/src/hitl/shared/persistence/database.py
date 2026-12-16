import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY,
    request_data TEXT NOT NULL,
    execution_type TEXT NOT NULL,
    current_phase TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'created', 'running', 'waiting_for_approval', 'completed', 'rejected', 'failed'
    )),
    outcome TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    workflow_id TEXT NOT NULL REFERENCES workflows(id),
    checkpoint TEXT NOT NULL,
    proposal_version TEXT NOT NULL,
    action_type TEXT NOT NULL,
    action_payload TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    resume_reference TEXT,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewer_id TEXT,
    decision_note TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    UNIQUE (workflow_id, checkpoint, proposal_version)
);

CREATE INDEX IF NOT EXISTS idx_approvals_status_created
    ON approvals(status, created_at);

CREATE TABLE IF NOT EXISTS continuations (
    id TEXT PRIMARY KEY,
    approval_id TEXT NOT NULL UNIQUE REFERENCES approvals(id),
    workflow_id TEXT NOT NULL REFERENCES workflows(id),
    action_reference TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_id TEXT NOT NULL REFERENCES workflows(id),
    approval_id TEXT,
    event_type TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS script_progress (
    workflow_id TEXT PRIMARY KEY REFERENCES workflows(id),
    script_id TEXT NOT NULL,
    script_version TEXT NOT NULL,
    arguments TEXT NOT NULL,
    current_step TEXT NOT NULL,
    completed_steps TEXT NOT NULL,
    outputs TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS simulated_deliveries (
    action_id TEXT PRIMARY KEY,
    workflow_id TEXT NOT NULL REFERENCES workflows(id),
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def sqlite_path(database_url: str) -> str:
    if not database_url.startswith("sqlite:///"):
        raise ValueError("DATABASE_URL must use sqlite:/// for the local MVP")
    path = database_url.removeprefix("sqlite:///")
    if path == ":memory:":
        return path
    return str(Path(path).resolve())


class Database:
    def __init__(self, database_url: str) -> None:
        self.path = sqlite_path(database_url)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as connection:
            connection.executescript(SCHEMA)

