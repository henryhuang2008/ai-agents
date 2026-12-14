import logging
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any

from langgraph.types import Command
from langsmith import Client
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.agent.checkpoints import postgres_saver
from app.agent.control import TERMINAL, locked_run
from app.agent.graph import build_graph, initial_state
from app.agent.state import AgentReport
from app.agent.store import RunCancelled, RunScope, RunStore, append_event
from app.agent.tools.common import aware
from app.core.config import Settings
from app.core.tracing import trace_run
from app.data.contracts import TimeRange
from app.llm.errors import GatewayError
from app.llm.gateway import litellm_transport
from app.llm.registry import resolve_model
from db.models import (
    ActionExecution,
    Approval,
    Investigation,
    InvestigationMessage,
    Service,
    utcnow,
)

_TEST_LOCK = threading.Lock()


@contextmanager
def run_lock(factory: sessionmaker[Session], run_id: uuid.UUID) -> Iterator[bool]:
    engine = factory.kw["bind"]
    if engine.dialect.name == "postgresql":
        key = int.from_bytes(run_id.bytes[:8], "big", signed=True)
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            locked = bool(
                connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
            )
            try:
                yield locked
            finally:
                if locked:
                    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
    else:
        # SQLite is only used by injected deterministic tests, never by the deployed worker.
        locked = _TEST_LOCK.acquire(blocking=False)
        try:
            yield locked
        finally:
            if locked:
                _TEST_LOCK.release()


def execute_agent(
    factory: sessionmaker[Session],
    run_id: uuid.UUID,
    settings: Settings,
    *,
    transport: Any = litellm_transport,
    checkpointer: Any = None,
    trace_client_factory: Any = Client,
) -> bool:
    with run_lock(factory, run_id) as acquired:
        if not acquired:
            return False
        with factory.begin() as db:
            row = db.scalar(
                select(Investigation).where(Investigation.id == run_id).with_for_update()
            )
            if not row or row.mode != "agent" or row.status in TERMINAL:
                return False
            decision = db.scalar(
                select(Approval).where(
                    Approval.investigation_id == run_id,
                    Approval.status.in_(["approved", "rejected"]),
                )
            )
            if row.status == "awaiting_approval" and decision is None:
                return False
            if (
                not row.dataset_id
                or not row.service_id
                or not row.window_start
                or not row.window_end
            ):
                raise ValueError("Agent run has no validated scope")
            service = db.get(Service, row.service_id)
            assert (
                service and row.environment and row.provider and row.model and row.provider_endpoint
            )
            limits = row.run_limits or {}
            started = row.started_at or utcnow()
            row.started_at = started
            row.deadline_at = row.deadline_at or (utcnow() if decision else started) + timedelta(
                seconds=limits["run_timeout"]
            )
            row.status = "running"
            row.updated_at = utcnow()
            append_event(
                db,
                run_id,
                "agent/started",
                "investigation.started",
                {"message": "Investigating the selected service and time range."},
            )
            scope = RunScope(
                run_id,
                row.dataset_id,
                service.name,
                row.environment,
                TimeRange(start=aware(row.window_start), end=aware(row.window_end)),
                row.deadline_at,
                limits["max_steps"],
                limits["max_tools"],
                limits["request_timeout"],
                limits["max_retries"],
            )
            request_id = row.request_id
            prompt, provider, model, endpoint = (
                row.prompt,
                row.provider,
                row.model,
                row.provider_endpoint,
            )
        store = RunStore(factory, scope)
        try:
            # Approval/action replay does not need a provider key or another model call.
            # Fresh model requests validate the key in RunStore after checking saved responses.
            profile = resolve_model(
                settings, provider=provider, model=model, base_url=endpoint, require_key=False
            )
            store.guard()
            with trace_run(
                settings,
                run_id,
                {
                    "provider": provider,
                    "model": model,
                    "environment": scope.environment,
                    **({"request_id": request_id} if request_id else {}),
                },
                client_factory=trace_client_factory,
            ) as tracing:
                with factory.begin() as db:
                    record = db.get(Investigation, run_id)
                    assert record
                    record.trace_id = tracing["run_id"] if tracing["callbacks"] else None
                config = {
                    **tracing,
                    "configurable": {"thread_id": str(run_id)},
                    "recursion_limit": scope.max_steps * 3 + 8,
                }

                paused = False

                def invoke(saver: Any) -> Any:
                    nonlocal paused
                    graph = build_graph(store, profile, transport, saver)
                    checkpoint = graph.get_state(config)
                    if checkpoint.values and not checkpoint.next:
                        return checkpoint.values
                    has_interrupt = any(task.interrupts for task in checkpoint.tasks)
                    payload: Any = (
                        Command(resume={"decision_saved": True})
                        if has_interrupt and decision
                        else None
                        if checkpoint.values
                        else initial_state(prompt, store)
                    )
                    result = graph.invoke(payload, config=config)
                    saved = graph.get_state(config)
                    # Recover a crash between committing the proposal and saving its interrupt,
                    # or a decision that races the first interrupt. Database authorization still
                    # gates the action node; the resume payload itself grants no permission.
                    if saved.next and any(task.interrupts for task in saved.tasks):
                        with factory.begin() as db:
                            accepted = db.scalar(
                                select(Approval.id).where(
                                    Approval.investigation_id == run_id,
                                    Approval.status.in_(["approved", "rejected"]),
                                )
                            )
                            if accepted:
                                record = locked_run(db, run_id)
                                record.status = "running"
                                record.deadline_at = record.deadline_at or (
                                    utcnow() + timedelta(seconds=limits["run_timeout"])
                                )
                                store.scope = replace(store.scope, deadline=record.deadline_at)
                        if accepted:
                            result = graph.invoke(
                                Command(resume={"decision_saved": True}), config=config
                            )
                            saved = graph.get_state(config)
                    paused = bool(saved.next)
                    return result

                if checkpointer is not None:
                    state = invoke(checkpointer)
                else:
                    with postgres_saver(factory.kw["bind"]) as saver:
                        state = invoke(saver)
            if paused:
                return True
            report = AgentReport.model_validate(state["report"])
            with factory.begin() as db:
                record = locked_run(db, run_id)
                record.status, record.report, record.result = (
                    state.get("finish_status", "completed"),
                    report.model_dump(mode="json"),
                    report.display(),
                )
                execution = db.scalar(
                    select(ActionExecution).where(ActionExecution.investigation_id == run_id)
                )
                if execution:
                    record.result += "\n\nSimulated rollback recorded. " + (
                        "Simulated recovery verification passed; no infrastructure was changed."
                        if execution.verification
                        else "Verification pending."
                    )
                record.updated_at = utcnow()
                append_event(
                    db,
                    run_id,
                    "agent/finished",
                    "investigation.completed"
                    if record.status == "completed"
                    else "investigation.finished",
                    {
                        "message": "Investigation report saved. "
                        + (
                            "Simulated recovery verified."
                            if execution
                            else "No recovery action was executed."
                        ),
                        "outcome": report.outcome,
                        "mode": "agent",
                    },
                )
        except RunCancelled:
            return True
        except OperationalError:
            raise
        except Exception as failure:
            error = (
                failure
                if isinstance(failure, GatewayError)
                else GatewayError(
                    "agent_error",
                    "Investigation failed. Review diagnostics or try again.",
                )
            )
            logging.getLogger(__name__).warning(
                "agent_failed investigation_id=%s code=%s error_type=%s",
                run_id,
                error.code,
                type(failure).__name__,
            )
            with factory.begin() as db:
                record = db.scalar(
                    select(Investigation).where(Investigation.id == run_id).with_for_update()
                )
                assert record
                if record.status in {"cancelled", "escalated"}:
                    return True
                failed_action_id = db.scalar(
                    select(ActionExecution.id).where(ActionExecution.investigation_id == run_id)
                )
                failure_message = (
                    "Investigation stopped after a simulated rollback was recorded. "
                    "Verification did not complete. Review the saved action and diagnostics."
                    if failed_action_id
                    else str(error)
                )
                record.status, record.error_code, record.result = (
                    "failed",
                    error.code,
                    failure_message,
                )
                for message in db.scalars(
                    select(InvestigationMessage).where(
                        InvestigationMessage.investigation_id == run_id,
                        InvestigationMessage.status == "streaming",
                    )
                ):
                    message.status = "interrupted"
                record.updated_at = utcnow()
                append_event(
                    db,
                    run_id,
                    "agent/failed",
                    "investigation.failed",
                    {
                        "message": failure_message,
                        "code": error.code,
                        "mode": "agent",
                        "action_already_recorded": bool(failed_action_id),
                    },
                )
        return True
