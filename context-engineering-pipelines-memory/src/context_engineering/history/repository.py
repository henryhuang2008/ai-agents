"""Scoped append-only history with retry-safe IDs and thread-global ordering."""

from psycopg.types.json import Jsonb

from context_engineering.history.models import HistoryEvent
from context_engineering.storage.postgres import PersistenceConflict, task_key


class HistoryRepository:
    def __init__(self, database):
        self.connection = database.connection

    def get(self, identity, event_id):
        row = self.connection.execute(
            """SELECT payload FROM context_memory.events
            WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) AND event_id=%s""",
            (*task_key(identity), event_id),
        ).fetchone()
        return HistoryEvent.model_validate(row["payload"]) if row else None

    def record(self, event):
        with self.connection.transaction():
            old = self.connection.execute(
                "SELECT payload FROM context_memory.events WHERE owner_id=%s AND project_id=%s AND event_id=%s",
                (event.identity.owner_id, event.identity.project_id, event.event_id),
            ).fetchone()
            if old:
                saved = HistoryEvent.model_validate(old["payload"])
                ignored = {"sequence", "run_id", "occurred_at"}
                if saved.model_dump(exclude=ignored) != event.model_dump(exclude=ignored):
                    raise PersistenceConflict("event ID reused with different contents or task identity")
                return saved
            sequence = self.connection.execute(
                """UPDATE context_memory.threads SET next_sequence=next_sequence+1
                WHERE (owner_id,project_id,thread_id)=(%s,%s,%s) RETURNING next_sequence-1 AS value""",
                task_key(event.identity)[:3],
            ).fetchone()["value"]
            saved = event.model_copy(update={"sequence": sequence})
            self.connection.execute(
                """INSERT INTO context_memory.events(owner_id,project_id,thread_id,task_id,event_id,sequence,payload)
                VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (*task_key(saved.identity), saved.event_id, saved.sequence, Jsonb(saved.model_dump(mode="json"))),
            )
            return saved

    def list_thread(self, identity):
        rows = self.connection.execute(
            """SELECT payload FROM context_memory.events WHERE (owner_id,project_id,thread_id)=(%s,%s,%s)
            ORDER BY sequence""", task_key(identity)[:3],
        ).fetchall()
        return [HistoryEvent.model_validate(row["payload"]) for row in rows]
