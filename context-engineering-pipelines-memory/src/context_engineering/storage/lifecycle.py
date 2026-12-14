"""Explicit retention/forget operations; no background or destructive startup cleanup."""

from datetime import timedelta
from context_engineering.contracts import utc_now
from context_engineering.storage.postgres import PersistenceConflict, checkpoint_thread, task_key


class LifecycleService:
    def __init__(self, persistence, settings):
        self.persistence, self.settings = persistence, settings
        self.connection = persistence.database.connection

    def purge_thread(self, identity):
        with self.persistence.database.lock_thread(identity):
            tasks = self.connection.execute(
                "SELECT status FROM context_memory.tasks WHERE (owner_id,project_id,thread_id)=(%s,%s,%s)", task_key(identity)[:3],
            ).fetchall()
            if any(row["status"] != "completed" for row in tasks):
                raise PersistenceConflict("unfinished conversations are protected from retention cleanup")
            events = self.persistence.history.list_thread(identity)
            event_ids = {event.event_id for event in events}
            rows = self.connection.execute(
                "SELECT * FROM context_memory.artifacts WHERE (owner_id,project_id,thread_id)=(%s,%s,%s)", task_key(identity)[:3],
            ).fetchall()
            artifact_ids = {row["artifact_id"] for row in rows}
            from context_engineering.contracts import Scope
            scope = Scope(owner_id=identity.owner_id, project_id=identity.project_id)
            with self.persistence.memory.locked(scope):
                affected = [record for record, _ in self.persistence.memory.store.scan(scope)
                            if any((source.kind == "event" and source.source_id in event_ids)
                                   or (source.kind == "artifact" and source.source_id in artifact_ids) for source in record.sources)]
            for record in affected:
                self.persistence.memory.delete(scope, record.memory_type, record.memory_id)
            self.persistence.checkpointer.delete_thread(checkpoint_thread(identity))
            with self.connection.transaction():
                for table in ["call_traces", "operations", "artifacts", "events", "runs", "tasks", "threads"]:
                    # Table names are a fixed allowlist, never user/model supplied.
                    self.connection.execute(
                        f"DELETE FROM context_memory.{table} WHERE (owner_id,project_id,thread_id)=(%s,%s,%s)", task_key(identity)[:3],
                    )
            for row in rows:
                self.persistence.artifacts._path(row["metadata"]["relative_path"]).unlink(missing_ok=True)
            return {"events": len(events), "artifacts": len(rows), "memories": len(affected)}

    def plan(self, scope, *, now=None):
        now = now or utc_now()
        thresholds = [self.settings.history_retention_days, self.settings.task_retention_days,
                      self.settings.checkpoint_retention_days, self.settings.artifact_retention_days]
        expired = []
        with self.persistence.memory.locked(scope):
            records = list(self.persistence.memory.store.scan(scope))
        expired = [record for record, _ in records if record.expires_at and record.expires_at <= now]
        protected_sources = {source.source_id for record, _ in records if record not in expired and record.superseded_at is None
                             for source in record.sources}
        threads = []
        if all(value is not None for value in thresholds):
            cutoff = now - timedelta(days=max(thresholds))
            rows = self.connection.execute(
                """SELECT thread_id,max(updated_at) AS last_change,bool_and(status='completed') AS complete
                FROM context_memory.tasks WHERE owner_id=%s AND project_id=%s GROUP BY thread_id""",
                (scope.owner_id, scope.project_id),
            ).fetchall()
            for row in rows:
                if not row["complete"] or row["last_change"] >= cutoff:
                    continue
                sources = self.connection.execute(
                    "SELECT event_id AS id FROM context_memory.events WHERE owner_id=%s AND project_id=%s AND thread_id=%s",
                    (scope.owner_id, scope.project_id, row["thread_id"]),
                ).fetchall()
                artifacts = self.connection.execute(
                    "SELECT artifact_id AS id FROM context_memory.artifacts WHERE owner_id=%s AND project_id=%s AND thread_id=%s",
                    (scope.owner_id, scope.project_id, row["thread_id"]),
                ).fetchall()
                if not ({item["id"] for item in sources + artifacts} & protected_sources):
                    threads.append(row["thread_id"])
        return {"expired_memories": [(record.memory_type, record.memory_id) for record in expired], "threads": threads}

    def cleanup(self, scope, *, apply=False, now=None):
        now = now or utc_now()
        plan = self.plan(scope, now=now)
        if not apply:
            return plan
        for kind, key in plan["expired_memories"]:
            self.persistence.memory.delete(scope, kind, key)
        for thread in plan["threads"]:
            from context_engineering.contracts import TaskIdentity
            self.purge_thread(TaskIdentity(**scope.model_dump(), thread_id=thread, task_id="retention"))
        if self.settings.trace_retention_days is not None:
            self.connection.execute(
                "DELETE FROM context_memory.call_traces WHERE owner_id=%s AND project_id=%s AND created_at<%s AND status<>'running'",
                (scope.owner_id, scope.project_id, now - timedelta(days=self.settings.trace_retention_days)),
            )
        return plan
