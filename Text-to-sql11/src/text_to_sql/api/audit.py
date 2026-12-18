"""Store only bounded, redacted operational fields for the local API."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

SAFE_TRACE = (
    "model", "catalog_version", "index_version", "context_fingerprint", "grounding_mode",
    "elapsed_ms", "provider_requests", "chat_requests", "embedding_requests", "repairs",
    "prompt_tokens", "completion_tokens", "cached_prompt_tokens", "usage_responses", "phases",
    "embedding_tokens", "embedding_usage_responses",
)


class AuditLog:
    def __init__(self, path, days=7):
        self.path = path
        self.days = days

    def record(self, request_id, profile, action, outcome):
        trace = outcome.get("trace", {})
        metrics = {key: trace[key] for key in SAFE_TRACE if key in trace}
        metrics.update(
            rows=len(outcome.get("rows", [])),
            data_bytes=outcome.get("data_bytes", 0),
            truncated=outcome.get("truncated", False),
        )
        if isinstance(trace.get("embedding"), dict):
            metrics["embedding"] = {key: trace["embedding"][key] for key in ("model", "dimensions")
                                    if key in trace["embedding"]}
        now = datetime.now(timezone.utc)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    request_id TEXT PRIMARY KEY, timestamp TEXT, profile TEXT,
                    action TEXT, status TEXT, metrics TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS event_time ON events(timestamp)")
            db.execute("DELETE FROM events WHERE timestamp < ?", ((now - timedelta(days=self.days)).isoformat(),))
            db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)", (
                request_id, now.isoformat(), profile, action, outcome["status"], json.dumps(metrics),
            ))

    def counts(self):
        if not self.path.exists():
            return []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=self.days)).isoformat()
        with closing(sqlite3.connect(self.path)) as db:
            return [
                {"action": action, "status": status, "count": count}
                for action, status, count in db.execute(
                    "SELECT action, status, COUNT(*) FROM events WHERE timestamp >= ? "
                    "GROUP BY action, status ORDER BY action, status", (cutoff,),
                )
            ]
