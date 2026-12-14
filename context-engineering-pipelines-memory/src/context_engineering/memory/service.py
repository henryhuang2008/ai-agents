"""Memory lifecycle with durable Store-write intents and explicit evidence policies."""

from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
import json

from psycopg.types.json import Jsonb

from context_engineering.contracts import Scope, SourceReference, TaskIdentity, stable_id, utc_now
from context_engineering.history.models import HistoryEvent
from context_engineering.memory.models import EpisodicMemory, SemanticMemory, ProceduralMemory
from context_engineering.memory.retrieval import eligible, rank_memories
from context_engineering.memory.validation import CANONICAL_STEPS, FACT_FIELDS, diagnostic_payload, episode_outcome, reject_secrets
from context_engineering.storage.postgres import PersistenceConflict
from context_engineering.storage.artifacts import ArtifactIntegrityError


class MemoryService:
    def __init__(self, database, store, artifacts, settings):
        self.database, self.store, self.artifacts, self.settings = database, store, artifacts, settings
        self.connection = database.connection

    @contextmanager
    def locked(self, scope):
        key = json.dumps(["memory", scope.owner_id, scope.project_id])
        if not self.connection.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok", (key,)).fetchone()["ok"]:
            raise PersistenceConflict("memory scope is being updated; retry the task")
        try:
            self._flush(scope)
            yield
        finally:
            self.connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))

    def _flush(self, scope):
        jobs = self.connection.execute(
            """SELECT * FROM context_memory.memory_jobs WHERE owner_id=%s AND project_id=%s
            AND status='pending' ORDER BY created_at,job_id""", (scope.owner_id, scope.project_id),
        ).fetchall()
        for job in jobs:
            for change in job["changes"]:
                if change["action"] == "put":
                    self.store.put(scope, change["type"], change["id"], change["envelope"])
                else:
                    self.store.delete(scope, change["type"], change["id"])
            # Finished write intents retain IDs, not duplicate copies of memory content.
            self.connection.execute(
                "UPDATE context_memory.memory_jobs SET status='done',changes='[]' WHERE owner_id=%s AND project_id=%s AND job_id=%s",
                (scope.owner_id, scope.project_id, job["job_id"]),
            )

    def _job(self, scope, job_id, changes, result):
        self.connection.execute(
            """INSERT INTO context_memory.memory_jobs(owner_id,project_id,job_id,changes,result)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (scope.owner_id, scope.project_id, job_id, Jsonb(changes), Jsonb(result)),
        )
        self._flush(scope)
        return self.connection.execute(
            "SELECT result FROM context_memory.memory_jobs WHERE owner_id=%s AND project_id=%s AND job_id=%s",
            (scope.owner_id, scope.project_id, job_id),
        ).fetchone()["result"]

    def source_events(self, record):
        events = []
        for source in record.sources:
            if source.kind == "event":
                row = self.connection.execute(
                    "SELECT payload FROM context_memory.events WHERE owner_id=%s AND project_id=%s AND event_id=%s",
                    (record.scope.owner_id, record.scope.project_id, source.source_id),
                ).fetchone()
                if row is None:
                    raise ValueError("memory source does not exist in scope")
                events.append(HistoryEvent.model_validate(row["payload"]))
            else:
                row = self.connection.execute(
                    "SELECT thread_id,task_id FROM context_memory.artifacts WHERE owner_id=%s AND project_id=%s AND artifact_id=%s",
                    (record.scope.owner_id, record.scope.project_id, source.source_id),
                ).fetchone()
                if row is None:
                    raise ValueError("artifact source does not exist in scope")
                self.artifacts.read(TaskIdentity(**record.scope.model_dump(), **row), source.source_id)
        return events

    def _save(self, record, origin, policy):
        scope = Scope(owner_id=origin.owner_id, project_id=origin.project_id)
        if scope != record.scope:
            raise ValueError("memory owner/project differs from origin")
        events = self.source_events(record)
        if any(event.identity != origin for event in events):
            raise ValueError("new memory sources must belong to its origin task")
        secrets = [secret.get_secret_value() for secret in (self.settings.deepseek_api_key, self.settings.database_url) if secret]
        reject_secrets(record, secrets)
        observed_at = max((event.occurred_at for event in events), default=utc_now())
        semantic = record.model_dump(mode="json", exclude={
            "memory_id", "created_at", "updated_at", "verified_at", "observed_at", "expires_at", "superseded_at", "version", "supersedes_id",
        })
        fingerprint = sha256(json.dumps(semantic, sort_keys=True).encode()).hexdigest()
        job_id = stable_id("write", origin, fingerprint)
        now = utc_now()
        with self.locked(scope):
            previous_job = self.connection.execute(
                "SELECT result FROM context_memory.memory_jobs WHERE owner_id=%s AND project_id=%s AND job_id=%s",
                (scope.owner_id, scope.project_id, job_id),
            ).fetchone()
            if previous_job:
                return previous_job["result"][0]
            existing = list(self.store.scan(scope))
            current = [item for item, _ in existing if eligible(item, now) and item.memory_type == record.memory_type]
            changes = []
            previous = None
            if record.verification_status != "candidate":
                for item in current:
                    same = (record.memory_type == "semantic" and item.service == record.service and item.fact_key == record.fact_key)
                    if same and item.value == record.value:
                        confirmations = []
                        if observed_at > (item.observed_at or item.created_at):
                            envelope = next(envelope for previous_record, envelope in existing if previous_record.memory_id == item.memory_id)
                            refreshed = item.model_copy(update={"sources": record.sources, "content": record.content,
                                "observed_at": observed_at, "updated_at": now,
                                "verified_at": now if item.verification_status == "verified" else None,
                                "expires_at": now + timedelta(days=self.settings.memory_retention_days) if self.settings.memory_retention_days else None})
                            envelope.update(record=refreshed.model_dump(mode="json"), origin=origin.model_dump())
                            confirmations.append({"action": "put", "type": item.memory_type, "id": item.memory_id, "envelope": envelope})
                        return self._job(scope, job_id, confirmations, [item.memory_id])[0]
                    if same:
                        if observed_at <= (item.observed_at or item.created_at):
                            return self._job(scope, job_id, [], [item.memory_id])[0]
                        previous = item
                    if record.memory_type == "procedural" and item.service == record.service and item.steps == record.steps and item.applicability == record.applicability:
                        return self._job(scope, job_id, [], [item.memory_id])[0]
            update = {"memory_id": stable_id("mem", origin, fingerprint), "created_at": now, "updated_at": now,
                      "observed_at": observed_at, "version": 1, "supersedes_id": None, "superseded_at": None,
                      "expires_at": None}
            if self.settings.memory_retention_days is not None:
                update["expires_at"] = now + timedelta(days=self.settings.memory_retention_days)
            if record.verification_status == "verified":
                update["verified_at"] = now
            if previous:
                old_envelope = next(envelope for item, envelope in existing if item.memory_id == previous.memory_id)
                old_envelope["record"] = previous.model_copy(update={"superseded_at": now, "updated_at": now}).model_dump(mode="json")
                changes.append({"action": "put", "type": previous.memory_type, "id": previous.memory_id, "envelope": old_envelope})
                update.update(version=previous.version + 1, supersedes_id=previous.memory_id)
            saved = record.model_copy(update=update)
            changes.append({"action": "put", "type": saved.memory_type, "id": saved.memory_id,
                            "envelope": {"record": saved.model_dump(mode="json"), "origin": origin.model_dump(), "policy": policy}})
            return self._job(scope, job_id, changes, [saved.memory_id])[0]

    def save_candidate(self, record, origin):
        record = record.model_copy(update={"verification_status": "candidate", "verified_at": None})
        return self._save(record, origin, "untrusted_extraction")

    def save_fact(self, record, origin):
        events = self.source_events(record)
        field = FACT_FIELDS.get(record.fact_key)
        supported = False
        for event in events:
            if field and event.data.get("name") == "read_configuration":
                payload = diagnostic_payload(event, self.artifacts)
                supported |= (field in payload and json.dumps(payload[field], sort_keys=True) == json.dumps(record.value, sort_keys=True)
                              and payload.get("service") == record.service)
        if not supported:
            raise ValueError("fact must exactly match a supported diagnostic field")
        now = utc_now()
        return self._save(record.model_copy(update={"verification_status": "verified", "verified_at": now, "updated_at": now,
            "content": f"{record.service} {record.fact_key} = {json.dumps(record.value)}", "tags": [record.service, "configuration"]}), origin, "diagnostic_field_match")

    def save_preference(self, record, origin):
        if not record.fact_key.startswith("preference."):
            raise ValueError("user preferences must use the preference namespace")
        events = self.source_events(record)
        if not any(event.kind == "user" and event.data.get("preferences", {}).get(record.fact_key) == record.value
                   and record.fact_key in event.data.get("preferences", {}) for event in events):
            raise ValueError("preference requires an explicit structured user statement")
        return self._save(record.model_copy(update={"verification_status": "user_stated", "verified_at": None,
            "content": f"User stated {record.fact_key} = {json.dumps(record.value)}"}), origin, "explicit_user_statement")

    def save_procedure(self, record, origin):
        names = {event.data.get("name") for event in self.source_events(record) if event.kind == "tool_result"}
        if record.steps != CANONICAL_STEPS or not set(CANONICAL_STEPS) <= names or record.applicability != "checkout connection timeouts":
            raise ValueError("only the evidenced read-only diagnostic workflow can be verified")
        now = utc_now()
        return self._save(record.model_copy(update={"verification_status": "verified", "verified_at": now, "updated_at": now,
            "content": "Read-only connection timeout investigation"}), origin, "completed_diagnostic_workflow")

    def save_episode(self, record, origin):
        events = self.source_events(record)
        names = {event.data.get("name") for event in events if event.kind == "tool_result"}
        connections = [diagnostic_payload(event, self.artifacts) for event in events
                       if event.kind == "tool_result" and event.data.get("name") == "read_connections"]
        if not set(CANONICAL_STEPS) <= names or not connections or record.outcome != episode_outcome(connections[-1]) or record.actions != CANONICAL_STEPS:
            raise ValueError("episode outcome must match diagnostics and cannot invent remediation")
        now = utc_now()
        return self._save(record.model_copy(update={"verification_status": "verified", "verified_at": now, "updated_at": now,
            "content": episode_outcome(connections[-1])}), origin, "observed_diagnostic_episode")

    def finalize(self, state):
        origin = state["identity"]
        scope = Scope(owner_id=origin.owner_id, project_id=origin.project_id)
        ids = [self.save_candidate(item, origin) for item in state["extraction"].candidates]
        observations = {item["tool"]: item for item in state["observations"]}
        config = observations["read_configuration"]
        # Resolve the full artifact rather than trusting a possibly truncated context excerpt.
        config_data = self.artifacts.read(origin, config["artifact"]["artifact_id"])
        connections = observations["read_connections"]
        connection_data = self.artifacts.read(origin, connections["artifact"]["artifact_id"])
        sources = [SourceReference.model_validate(observations[name]["source"]) for name in CANONICAL_STEPS]
        for key, field in FACT_FIELDS.items():
            ids.append(self.save_fact(SemanticMemory(
                scope=scope, service=config_data["service"], fact_key=key, value=config_data[field],
                content=f"{config_data['service']} {key} = {json.dumps(config_data[field])}", sources=[sources[0]],
            ), origin))
        ids.append(self.save_episode(EpisodicMemory(
            scope=scope, service=config_data["service"], content=episode_outcome(connection_data),
            situation=state["goal"], actions=CANONICAL_STEPS, outcome=episode_outcome(connection_data),
            sources=sources, tags=["checkout", "timeout", "connection-pool"],
        ), origin))
        ids.append(self.save_procedure(ProceduralMemory(
            scope=scope, service=config_data["service"], content="Read-only connection timeout investigation",
            applicability="checkout connection timeouts", steps=CANONICAL_STEPS, sources=sources,
            tags=["checkout", "timeout", "diagnostic"],
        ), origin))
        return list(dict.fromkeys(ids))

    def retrieve(self, query, *, now=None):
        with self.locked(query.scope):
            records = []
            for record, _ in self.store.scan(query.scope, query.memory_types):
                if not eligible(record, now or utc_now()):
                    continue
                try:
                    for event in self.source_events(record):
                        if event.kind == "tool_result":
                            diagnostic_payload(event, self.artifacts)
                except (ValueError, ArtifactIntegrityError):
                    continue
                records.append(record)
            return rank_memories(records, query, now=now)

    def delete(self, scope, memory_type, memory_id):
        with self.locked(scope):
            if not self.store.get(scope, memory_type, memory_id):
                return
            self._job(scope, f"delete:{memory_id}", [{"action": "delete", "type": memory_type, "id": memory_id}], [])
            self.connection.execute(
                "DELETE FROM context_memory.call_traces WHERE owner_id=%s AND project_id=%s AND metadata->'memory_ids' ? %s",
                (scope.owner_id, scope.project_id, memory_id),
            )

    def preferences(self, scope):
        with self.locked(scope):
            result = []
            for record, _ in self.store.scan(scope, ["semantic"]):
                if record.fact_key.startswith("preference.") and record.verification_status == "user_stated" and eligible(record, utc_now()):
                    try:
                        self.source_events(record)
                    except ValueError:
                        continue
                    result.append(record)
            return sorted(result, key=lambda item: (item.fact_key, item.memory_id))

    def expire(self, scope, memory_type, memory_id):
        with self.locked(scope):
            envelope = self.store.get(scope, memory_type, memory_id)
            if envelope:
                envelope["record"]["expires_at"] = utc_now().isoformat()
                self._job(scope, f"expire:{memory_id}", [{"action": "put", "type": memory_type, "id": memory_id, "envelope": envelope}], [memory_id])
