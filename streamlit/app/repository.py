import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator

from app.models import ProposalDraft, StaleProposalError


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def initialize(conn: sqlite3.Connection, data_dir: Path) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY, customer TEXT NOT NULL, subject TEXT NOT NULL,
            message TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, history TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS articles (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS proposals (
            id INTEGER PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES tickets(id),
            version INTEGER NOT NULL, priority TEXT NOT NULL, reply_draft TEXT NOT NULL,
            reason TEXT NOT NULL, article_ids TEXT NOT NULL, model TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(ticket_id, version)
        );
        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY, proposal_id INTEGER NOT NULL UNIQUE REFERENCES proposals(id),
            decision TEXT NOT NULL CHECK(decision IN ('approved', 'rejected')),
            final_priority TEXT NOT NULL, final_reply TEXT NOT NULL,
            reviewer TEXT NOT NULL, note TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """)
    with conn:
        for ticket in json.loads((data_dir / "sample_tickets.json").read_text(encoding="utf-8")):
            conn.execute("INSERT OR IGNORE INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (ticket["id"], ticket["customer"], ticket["subject"], ticket["message"],
                          ticket["priority"], ticket["status"], ticket["created_at"], json.dumps(ticket["history"])))
        for article in json.loads((data_dir / "sample_kb.json").read_text(encoding="utf-8")):
            conn.execute("INSERT OR IGNORE INTO articles VALUES (?, ?, ?)",
                         (article["id"], article["title"], article["body"]))


def tickets(conn: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in conn.execute("""SELECT t.*,
        (SELECT d.reviewer FROM proposals p JOIN decisions d ON d.proposal_id = p.id
         WHERE p.ticket_id = t.id ORDER BY d.id DESC LIMIT 1) AS reviewer
        FROM tickets t ORDER BY t.created_at DESC""")]


def ticket(conn: sqlite3.Connection, ticket_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row) if row else None


def articles(conn: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in conn.execute("SELECT * FROM articles ORDER BY id")]


def search_kb(conn: sqlite3.Connection, query: str) -> list[dict]:
    words = [word.lower() for word in query.split() if len(word) > 2]
    scored = [(sum(word in (a["title"] + " " + a["body"]).lower() for word in words), a) for a in articles(conn)]
    return [a for score, a in sorted(scored, key=lambda item: item[0], reverse=True) if score > 0][:3]


def get_ticket_history(conn: sqlite3.Connection, ticket_id: str) -> list[str]:
    item = ticket(conn, ticket_id)
    return json.loads(item["history"]) if item else []


def save_proposal(conn: sqlite3.Connection, ticket_id: str, draft: ProposalDraft, model: str) -> dict:
    with conn:
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM proposals WHERE ticket_id = ?", (ticket_id,)).fetchone()[0]
        cur = conn.execute("INSERT INTO proposals (ticket_id, version, priority, reply_draft, reason, article_ids, model) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (ticket_id, version, draft.priority, draft.reply_draft, draft.reason, json.dumps(draft.article_ids), model))
    return proposal(conn, cur.lastrowid)


def proposal(conn: sqlite3.Connection, proposal_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    return dict(row) if row else None


def latest_proposal(conn: sqlite3.Connection, ticket_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM proposals WHERE ticket_id = ? ORDER BY version DESC LIMIT 1", (ticket_id,)).fetchone()
    return dict(row) if row else None


def save_decision(conn: sqlite3.Connection, proposal_id: int, decision: str, final_priority: str,
                  final_reply: str, reviewer: str, note: str) -> None:
    if decision not in {"approved", "rejected"} or final_priority not in {"low", "medium", "high"}:
        raise ValueError("Invalid review decision or priority")
    if decision == "approved" and not final_reply.strip():
        raise ValueError("An approved reply cannot be empty")
    if not reviewer.strip():
        raise ValueError("Enter a reviewer label")
    with conn:
        current = proposal(conn, proposal_id)
        if not current or latest_proposal(conn, current["ticket_id"])["id"] != proposal_id:
            raise StaleProposalError("This proposal is no longer current")
        if conn.execute("SELECT 1 FROM decisions WHERE proposal_id = ?", (proposal_id,)).fetchone():
            raise StaleProposalError("This proposal has already been reviewed")
        conn.execute("INSERT INTO decisions (proposal_id, decision, final_priority, final_reply, reviewer, note) VALUES (?, ?, ?, ?, ?, ?)",
                     (proposal_id, decision, final_priority, final_reply, reviewer.strip(), note.strip()))
        if decision == "approved":
            conn.execute("UPDATE tickets SET status = 'ready_to_send', priority = ? WHERE id = ?", (final_priority, current["ticket_id"]))


def decision_for(conn: sqlite3.Connection, proposal_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM decisions WHERE proposal_id = ?", (proposal_id,)).fetchone()
    return dict(row) if row else None


def audit_rows(conn: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in conn.execute("""SELECT p.ticket_id, p.version, p.model, p.priority AS suggested_priority,
        p.reply_draft, p.reason, p.article_ids, p.created_at AS proposed_at,
        d.decision, d.final_priority, d.final_reply, d.reviewer, d.note, d.created_at AS reviewed_at
        FROM proposals p LEFT JOIN decisions d ON d.proposal_id = p.id ORDER BY p.id DESC""")]
