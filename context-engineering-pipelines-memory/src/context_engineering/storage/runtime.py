"""Durable start/resume with official checkpoints and application operation/history journals."""

from contextlib import contextmanager
from dataclasses import dataclass
import json

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Overwrite

from context_engineering.bootstrap import Foundation, prepare_foundation
from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput
from context_engineering.graph.builder import build_investigation_graph
from context_engineering.graph.state import ConversationSummary
from context_engineering.history.models import HistoryEvent
from context_engineering.history.repository import HistoryRepository
from context_engineering.llm.deepseek import DeepSeekAdapter
from context_engineering.prompts.loader import load_prompt_bytes
from context_engineering.storage.artifacts import ArtifactStore
from context_engineering.storage.checkpoints import open_checkpointer
from context_engineering.storage.operations import OperationJournal
from context_engineering.storage.postgres import PersistenceConflict, checkpoint_thread, connect_database
from context_engineering.storage.memory_store import open_memory_store
from context_engineering.memory.service import MemoryService
from context_engineering.prompts.releases import ReleaseRegistry
from context_engineering.observability.runs import ObservedAdapter
from context_engineering import __version__

WORKFLOW_VERSION = "4.0.0"


@dataclass
class PersistenceServices:
    database: object
    history: HistoryRepository
    artifacts: ArtifactStore
    operations: OperationJournal
    checkpointer: object
    memory: MemoryService


def manifest_for(foundation, backend, target_id):
    sources = {}
    for name, loaded in foundation.prompts.items():
        raw = loaded.source_bytes or (foundation.settings.prompt_dir / f"{name}.yaml").read_bytes()
        if load_prompt_bytes(raw).reference != loaded.reference:
            raise PersistenceConflict("prompt files changed while preparing the task")
        sources[name] = raw.decode("utf-8")
    registry = ReleaseRegistry(foundation.settings.prompt_manifest_dir, foundation.settings.prompt_release_dir)
    release_id = foundation.settings.prompt_release_id or registry.publish(foundation.settings.prompt_dir)
    released = registry.load(release_id)
    if {name: prompt.reference for name, prompt in released.items()} != {name: prompt.reference for name, prompt in foundation.prompts.items()}:
        raise PersistenceConflict("selected prompt release does not match the prepared templates")
    return {
        "workflow_version": WORKFLOW_VERSION, "backend": backend, "target_id": target_id,
        "application_version": __version__,
        "settings": {**foundation.settings.model_dump(mode="json"), "prompt_release_id": release_id}, "prompt_sources": sources,
        "prompt_release_id": release_id,
        "prompt_references": {name: prompt.reference.model_dump() for name, prompt in foundation.prompts.items()},
        "artifact_root": str(foundation.settings.artifact_dir.resolve()),
    }


def restore_foundation(manifest, current):
    if manifest["workflow_version"] not in {"3.0.0", WORKFLOW_VERSION}:
        raise PersistenceConflict("saved workflow version is incompatible; an explicit migration is required")
    if manifest["artifact_root"] != str(current.artifact_dir.resolve()):
        raise PersistenceConflict("artifact root changed; restore it or migrate stored artifact references")
    settings = Settings(
        _env_file=None, **manifest["settings"], deepseek_api_key=current.deepseek_api_key,
        database_url=current.database_url,
    )
    prompts = {name: load_prompt_bytes(raw.encode("utf-8")) for name, raw in manifest["prompt_sources"].items()}
    if {name: prompt.reference.model_dump() for name, prompt in prompts.items()} != manifest["prompt_references"]:
        raise PersistenceConflict("saved prompt content does not match its pinned references")
    if manifest.get("prompt_release_id"):
        try:
            released = ReleaseRegistry(settings.prompt_manifest_dir, settings.prompt_release_dir).load(manifest["prompt_release_id"])
            if {name: prompt.reference for name, prompt in released.items()} != {name: prompt.reference for name, prompt in prompts.items()}:
                raise ValueError("release and task snapshots disagree")
        except (OSError, ValueError, KeyError):
            raise PersistenceConflict("saved prompt release is unavailable or corrupt; restore it or migrate explicitly") from None
    settings = settings.model_copy(update={"trace_content_enabled": settings.trace_content_enabled and current.trace_content_enabled})
    # Recreate non-secret model settings without reading the current prompt files.
    from context_engineering.llm.contracts import ModelConfiguration
    return Foundation(settings, ModelConfiguration(
        model=settings.deepseek_model, base_url=settings.deepseek_base_url,
        thinking=settings.deepseek_thinking, max_output_tokens=settings.deepseek_max_output_tokens,
    ), prompts)


class PersistentRuntime:
    def __init__(self, settings, persistence, adapter=None):
        self.settings, self.persistence, self.adapter = settings, persistence, adapter
        self.injected_adapter = adapter
        self.foundation = None

    def run(self, request, diagnostics, *, constraints=None, pause_after_diagnostics=False, memory_enabled=True):
        database = self.persistence.database
        with database.lock_thread(request.identity):
            record = database.get_task(request.identity)
            if record is None:
                if request.mode != "start":
                    raise PersistenceConflict("no saved task exists in this owner/project/conversation scope")
                initial = prepare_foundation(self.settings)
                backend = self.injected_adapter.backend if self.injected_adapter else "deepseek"
                manifest = manifest_for(initial, backend, diagnostics.target_id)
                manifest["constraints"] = constraints if constraints is not None else [
                    "Read-only diagnostics; do not restart or mutate the service",
                ]
                manifest["memory_enabled"] = memory_enabled
                database.create_task(request, manifest)
                record = database.get_task(request.identity)
            original = InvestigationInput.model_validate(record["request"])
            if request.mode == "start" and (request.request_id != original.request_id or request.request != original.request):
                raise PersistenceConflict("task already exists with a different request; resume or use a new task ID")
            manifest = record["manifest"]
            backend = self.injected_adapter.backend if self.injected_adapter else "deepseek"
            if backend != manifest["backend"] or diagnostics.target_id != manifest["target_id"]:
                raise PersistenceConflict("saved backend or diagnostic target changed")
            if constraints is not None and constraints != manifest["constraints"]:
                raise PersistenceConflict("task constraints are pinned; start a new task to change them")
            self.foundation = restore_foundation(manifest, self.settings)
            # Late construction ensures a resumed live client uses the saved model/mode.
            base_adapter = self.injected_adapter or DeepSeekAdapter(self.foundation.settings)
            pipeline = manifest["workflow_version"] == WORKFLOW_VERSION
            self.adapter = ObservedAdapter(base_adapter, database, self.foundation.settings, request.identity, request.run_id, {
                "release_id": manifest.get("prompt_release_id"), "workflow_version": manifest["workflow_version"],
                "application_version": __version__, "tool_schema_version": "diagnostics.v1",
                "model_configuration": self.foundation.model_configuration.model_dump(),
            }) if pipeline else base_adapter
            self.persistence.memory.settings = self.foundation.settings
            self.persistence.operations.excerpt_bytes = self.foundation.settings.artifact_excerpt_bytes
            graph = build_investigation_graph(
                self.foundation, self.adapter, diagnostics, persistence=self.persistence,
                checkpointer=self.persistence.checkpointer, pause_after_diagnostics=pause_after_diagnostics,
                pipeline=pipeline,
            )
            config = {"configurable": {"thread_id": checkpoint_thread(request.identity)},
                      "recursion_limit": self.foundation.settings.max_tool_rounds * 4 + 15}
            snapshot = graph.get_state(config)
            values = snapshot.values or {}
            same_task = values and values.get("identity") == request.identity
            if same_task and values.get("workflow_version") != manifest["workflow_version"]:
                raise PersistenceConflict("checkpoint workflow version requires an explicit migration")
            if same_task:
                for reference in values.get("artifacts", []):
                    self.persistence.artifacts.read(request.identity, reference.artifact_id)
            if same_task and not snapshot.next:
                database.task_status(request.identity, "completed")
                return values
            if values and not same_task and snapshot.next:
                raise PersistenceConflict("another unfinished checkpoint occupies this conversation")
            database.begin_run(request)
            call_offset = len(self.adapter.calls)
            database.task_status(request.identity, "running")
            try:
                if same_task:
                    graph.update_state(config, {"run_id": request.run_id})
                    graph_input = None
                else:
                    graph_input = self.initial_state(original, request.run_id, values, manifest["constraints"])
                    graph_input.update(workflow_version=manifest["workflow_version"],
                        prompt_release_id=manifest.get("prompt_release_id"), memory_enabled=manifest.get("memory_enabled", True))
                # Sync durability waits for each saver write before advancing execution.
                result = graph.invoke(graph_input, config, durability="sync")
                paused = bool(graph.get_state(config).next)
                status = "waiting" if paused else "completed"
                database.task_status(request.identity, status)
                database.end_run(request, status, self.adapter.calls[call_offset:])
                return {**result, "status": status}
            except BaseException as error:
                database.task_status(request.identity, "failed")
                database.end_run(request, "failed", self.adapter.calls[call_offset:], type(error).__name__)
                raise

    def initial_state(self, original, run_id, previous, constraints):
        identity = original.identity
        event = self.persistence.history.get(identity, original.request_id) or self.persistence.history.record(HistoryEvent(
            event_id=original.request_id, identity=identity, run_id=original.run_id,
            sequence=1, kind="user", content=original.request,
            data={"constraints": constraints},
        ))
        if event.content != original.request or event.identity != identity:
            raise PersistenceConflict("saved initial request differs from task input")
        messages = [message for message in previous.get("messages", []) if not isinstance(message, SystemMessage)]
        messages = [
            SystemMessage(content=self.foundation.prompts["incident_agent"].render({"project_name": identity.project_id})),
            *messages,
            HumanMessage(id=original.request_id, content=json.dumps({
                "request": original.request, "constraints": constraints,
                "new_task": True, "instruction": "Collect fresh diagnostics for this task.",
            })),
        ]
        return {
            "identity": identity, "run_id": run_id, "status": "running", "goal": original.request,
            "constraints": constraints, "hypotheses": [], "findings": [], "completed_steps": [],
            "pending_steps": ["diagnostics", "report", "extract_candidates"],
            "messages": Overwrite(messages), "events": Overwrite([event]),
            "observations": Overwrite([]), "successful_tools": Overwrite([]),
            "summary": previous.get("summary", ConversationSummary()), "evidence": [], "artifacts": [],
            "selected_memory_ids": [], "tool_rounds": 0, "report": None, "extraction": None,
            "prompt_references": {name: loaded.reference for name, loaded in self.foundation.prompts.items()},
            "model_configuration": self.foundation.model_configuration, "workflow_version": WORKFLOW_VERSION,
            "saved_memory_ids": [], "memory_revisions": {}, "open_questions": [],
        }


@contextmanager
def open_persistent_runtime(settings=None, *, adapter=None):
    settings = settings if settings is not None else Settings()
    with connect_database(settings) as database, open_checkpointer(settings) as saver, open_memory_store(settings) as memory_store:
        history = HistoryRepository(database)
        artifacts = ArtifactStore(database, settings.artifact_dir)
        operations = OperationJournal(database, history, artifacts, settings.artifact_excerpt_bytes)
        memory = MemoryService(database, memory_store, artifacts, settings)
        services = PersistenceServices(database, history, artifacts, operations, saver, memory)
        yield PersistentRuntime(settings, services, adapter)
