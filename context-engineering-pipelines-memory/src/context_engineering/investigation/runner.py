"""Persistent investigation lifecycle and local recovery receipts; no command-line parser."""

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import tempfile
from typing import Literal

from context_engineering.config import Settings
from context_engineering.contracts import Contract, InvestigationInput, TaskIdentity, new_id, stable_id
from context_engineering.investigation.service import Scenario, load_scenario, run_incident_service
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.tools.diagnostics import Diagnostics


class SessionReceipt(Contract):
    request: InvestigationInput
    scenario: Scenario


def save_receipt(path, receipt):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as handle:
            temporary = Path(handle.name)
            handle.write(receipt.model_dump_json(indent=2).encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@dataclass
class InvestigationRun:
    state: dict
    model_configuration: object
    calls: list
    backend: str
    session_path: Path


def run_investigation(*, mode: Literal["start", "resume"], scenario_name: str,
                           session_path: Path, request_text: str, pause_after_diagnostics=False,
                           settings: Settings | None = None, adapter=None):
    settings = settings if settings is not None else Settings()
    if mode == "start":
        # Keep persisted scope IDs stable so existing conversations and memories remain reachable.
        request = InvestigationInput(
            mode="start", request_id=new_id("request"), request=request_text,
            identity=TaskIdentity(owner_id="demo_owner", project_id="checkout_demo",
                                  thread_id=new_id("thread"), task_id=new_id("task")),
        )
        receipt = SessionReceipt(request=request, scenario=load_scenario(scenario_name))
    elif mode == "resume":
        receipt = SessionReceipt.model_validate_json(session_path.read_text(encoding="utf-8"))
        request = InvestigationInput(identity=receipt.request.identity, mode="resume")
    else:
        raise ValueError("mode must be start or resume")
    # This durable target ID must stay compatible with saved task manifests.
    target = "checkout_demo:" + sha256(receipt.scenario.model_dump_json().encode()).hexdigest()
    with open_persistent_runtime(settings, adapter=adapter) as runtime:
        if mode == "start":
            # Preserve per-task receipts even when a later task replaces the latest pointer.
            archive = session_path.parent / "sessions" / (stable_id("session", request.identity, "receipt") + ".json")
            save_receipt(archive, receipt)
            save_receipt(session_path, receipt)
        with run_incident_service(receipt.scenario) as server:
            state = runtime.run(
                request, Diagnostics(server.base_url, target_id=target),
                pause_after_diagnostics=pause_after_diagnostics,
            )
        return InvestigationRun(state, runtime.foundation.model_configuration, list(runtime.adapter.calls),
                       runtime.adapter.backend, session_path)
