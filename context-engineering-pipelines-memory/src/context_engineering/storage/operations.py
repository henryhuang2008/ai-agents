"""A tool-operation journal, not a workflow snapshot or substitute checkpointer."""

from dataclasses import dataclass
import json

from psycopg.types.json import Jsonb

from context_engineering.contracts import SourceReference, stable_id
from context_engineering.history.models import HistoryEvent
from context_engineering.storage.postgres import PersistenceConflict, task_key


class OperationUncertain(RuntimeError):
    pass


@dataclass
class OperationOutcome:
    events: list
    observation: dict
    artifact: object


class OperationJournal:
    def __init__(self, database, history, artifacts, excerpt_bytes=4096):
        self.database, self.history, self.artifacts = database, history, artifacts
        self.connection = database.connection
        self.excerpt_bytes = excerpt_bytes

    def execute(self, identity, run_id, call_id, name, arguments, target_id, perform, *,
                read_only=False, reconcile=None):
        operation_id = stable_id("op", identity, call_id)
        intent_id = stable_id("evt", identity, f"{call_id}:intent")
        result_id = stable_id("evt", identity, f"{call_id}:result")
        with self.connection.transaction():
            old = self.connection.execute(
                "SELECT * FROM context_memory.operations WHERE owner_id=%s AND project_id=%s AND operation_id=%s FOR UPDATE",
                (identity.owner_id, identity.project_id, operation_id),
            ).fetchone()
            if old and (old["tool_name"] != name or old["arguments"] != arguments or old["target_id"] != target_id):
                raise PersistenceConflict("operation ID reused with different arguments or target")
            if not old:
                self.history.record(HistoryEvent(
                    event_id=intent_id, identity=identity, run_id=run_id, sequence=1,
                    kind="tool_call", tool_call_id=call_id, operation_id=operation_id,
                    data={"name": name, "arguments": arguments, "target_id": target_id},
                ))
                self.connection.execute(
                    """INSERT INTO context_memory.operations
                    (owner_id,project_id,thread_id,task_id,operation_id,tool_name,arguments,target_id,status,intent_event_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending',%s)""",
                    (*task_key(identity), operation_id, name, Jsonb(arguments), target_id, intent_id),
                )
        if old and old["status"] == "completed":
            return self._outcome(identity, old)
        result = None
        if old:
            result = reconcile(operation_id) if reconcile is not None else None
            decision = "external_result_reconciled" if result is not None else "read_only_resample"
            if result is None and not read_only:
                self.connection.execute(
                    """UPDATE context_memory.operations SET status='needs_reconciliation',updated_at=now()
                    WHERE owner_id=%s AND project_id=%s AND operation_id=%s""",
                    (identity.owner_id, identity.project_id, operation_id),
                )
                raise OperationUncertain("external outcome is unknown; reconcile before retrying")
            self.connection.execute(
                """UPDATE context_memory.operations SET reconciliation=%s,updated_at=now()
                WHERE owner_id=%s AND project_id=%s AND operation_id=%s""",
                (decision, identity.owner_id, identity.project_id, operation_id),
            )
        if result is None:
            result = perform(operation_id)
        with self.connection.transaction():
            artifact = self.artifacts.put(identity, result)
            raw = json.dumps(result, ensure_ascii=False).encode("utf-8")
            excerpt = result if len(raw) <= self.excerpt_bytes else {
                "excerpt": raw[:self.excerpt_bytes].decode("utf-8", errors="ignore"),
                "truncated": True, "artifact_id": artifact.artifact_id,
            }
            self.history.record(HistoryEvent(
                event_id=result_id, identity=identity, run_id=run_id, sequence=1,
                kind="tool_result", tool_call_id=call_id, operation_id=operation_id,
                content=json.dumps({"data": excerpt, "artifact": artifact.model_dump()}),
                data={"name": name},
            ))
            self.connection.execute(
                """UPDATE context_memory.operations SET status='completed',result_event_id=%s,artifact_id=%s,updated_at=now()
                WHERE owner_id=%s AND project_id=%s AND operation_id=%s""",
                (result_id, artifact.artifact_id, identity.owner_id, identity.project_id, operation_id),
            )
        row = self.connection.execute(
            "SELECT * FROM context_memory.operations WHERE owner_id=%s AND project_id=%s AND operation_id=%s",
            (identity.owner_id, identity.project_id, operation_id),
        ).fetchone()
        return self._outcome(identity, row)

    def _outcome(self, identity, row):
        intent = self.history.get(identity, row["intent_event_id"])
        result = self.history.get(identity, row["result_event_id"])
        if intent is None or result is None:
            raise PersistenceConflict("completed operation is missing its history records")
        self.artifacts.read(identity, row["artifact_id"])  # Verify before replaying references.
        content = json.loads(result.content)
        source = SourceReference(kind="event", source_id=result.event_id)
        return OperationOutcome(
            events=[intent, result], artifact=self.artifacts.reference(identity, row["artifact_id"]),
            observation={"tool": row["tool_name"], "source": source.model_dump(),
                         "data": content["data"], "artifact": content["artifact"]},
        )
