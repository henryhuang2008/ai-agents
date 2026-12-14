import asyncio
import hashlib
import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, convert_to_openai_messages
from langchain_core.runnables import RunnableConfig
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.tools.common import aware
from app.data.contracts import TimeRange
from app.llm.errors import GatewayError
from app.llm.gateway import LLMGateway
from app.llm.langchain_adapter import GatewayChatModel
from app.llm.registry import ModelProfile
from app.llm.schemas import ModelResponse
from db.models import (
    EvidenceItem,
    Investigation,
    InvestigationEvent,
    InvestigationMessage,
    ModelCall,
    ToolExecution,
    utcnow,
)


@dataclass(frozen=True)
class RunScope:
    run_id: uuid.UUID
    dataset_id: uuid.UUID
    service: str
    environment: str
    time_range: TimeRange
    deadline: datetime
    max_steps: int
    max_tools: int
    timeout: int
    retries: int


class RunCancelled(Exception):
    pass


def fingerprint(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def append_event(
    db: Session, run_id: uuid.UUID, key: str, kind: str, payload: dict[str, Any]
) -> None:
    # Row lock serializes sequence allocation with future API-side cancellation/approval events.
    db.scalar(select(Investigation.id).where(Investigation.id == run_id).with_for_update())
    if db.scalar(
        select(InvestigationEvent.id).where(
            InvestigationEvent.investigation_id == run_id,
            InvestigationEvent.event_key == key,
        )
    ):
        return
    sequence = (
        db.scalar(
            select(func.max(InvestigationEvent.sequence)).where(
                InvestigationEvent.investigation_id == run_id,
            )
        )
        or 0
    ) + 1
    db.add(
        InvestigationEvent(
            investigation_id=run_id, sequence=sequence, event_key=key, type=kind, payload=payload
        )
    )


class RunStore:
    def __init__(self, factory: sessionmaker[Session], scope: RunScope) -> None:
        self.factory = factory
        self.scope = scope

    def guard(self) -> None:
        with self.factory() as db:
            row = db.get(Investigation, self.scope.run_id)
            if row is None or row.status == "cancelled":
                raise RunCancelled()
        if utcnow() >= aware(self.scope.deadline):
            raise GatewayError(
                "run_timeout",
                "The investigation reached its time limit. Narrow the scope and start again.",
            )

    def lock_active(self, db: Session) -> None:
        row = db.scalar(
            select(Investigation).where(Investigation.id == self.scope.run_id).with_for_update()
        )
        if row is None or row.status == "cancelled":
            raise RunCancelled()

    def event(self, key: str, kind: str, message: str, **data: Any) -> None:
        self.guard()
        with self.factory.begin() as db:
            self.lock_active(db)
            append_event(db, self.scope.run_id, key, kind, {"message": message, **data})

    def draft(self, content: str, key: str, *, reset: bool = False) -> None:
        with self.factory.begin() as db:
            run = db.scalar(
                select(Investigation).where(Investigation.id == self.scope.run_id).with_for_update()
            )
            if run is None or run.status == "cancelled":
                raise RunCancelled()
            identifier = uuid.uuid5(self.scope.run_id, "message/report")
            row = db.scalar(
                select(InvestigationMessage).where(
                    InvestigationMessage.investigation_id == self.scope.run_id,
                    InvestigationMessage.message_key == "report",
                )
            )
            if row is None:
                row = InvestigationMessage(
                    id=identifier,
                    investigation_id=self.scope.run_id,
                    message_key="report",
                    role="assistant",
                    content="",
                    status="streaming",
                )
                db.add(row)
            offset = 0 if reset else len(row.content)
            delta = content[offset:]
            row.content, row.status = content, "streaming"
            append_event(
                db,
                self.scope.run_id,
                key,
                "message.reset" if reset else "message.delta",
                {"message_id": str(row.id), "text": delta, "offset": offset, "draft": True},
            )
            run.updated_at = utcnow()

    def cached_tool(
        self, call_key: str, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self.factory() as db:
            record = db.get(ToolExecution, uuid.uuid5(self.scope.run_id, f"tool/{call_key}"))
            if record:
                if record.request_hash != fingerprint({"name": name, "arguments": arguments}):
                    raise GatewayError(
                        "checkpoint_conflict",
                        "Saved tool context changed. Start a new investigation.",
                    )
                return record.result
        return None

    def save_tool(
        self, call_key: str, name: str, arguments: dict[str, Any], result: dict[str, Any]
    ) -> dict[str, Any]:
        summary_ref = f"scope:{self.scope.run_id}/tool:{fingerprint(call_key)[:20]}"
        envelope = {"tool": name, "summary_ref": summary_ref, "result": result}
        snapshots: dict[str, dict[str, Any]] = {
            summary_ref: {
                "source_type": "tool_error" if "error" in result else "tool_summary",
                "tool": name,
                "query": arguments,
                "result": result,
            }
        }

        def collect(value: Any, parent: dict[str, Any] | None = None) -> None:
            if isinstance(value, dict):
                if isinstance(value.get("evidence_ref"), str):
                    snapshots[value["evidence_ref"]] = {
                        **(parent or {}),
                        **value,
                        "source_type": value.get("source_type", "metric"),
                    }
                metadata = {
                    key: value[key] for key in ("metric_name", "unit", "labels") if key in value
                }
                for child in value.values():
                    collect(child, metadata or parent)
            elif isinstance(value, list):
                for child in value:
                    collect(child, parent)

        collect(result)
        with self.factory.begin() as db:
            self.lock_active(db)
            for ref, snapshot in snapshots.items():
                identifier = uuid.uuid5(self.scope.run_id, ref)
                if db.get(EvidenceItem, identifier) is None:
                    db.add(
                        EvidenceItem(
                            id=identifier,
                            investigation_id=self.scope.run_id,
                            evidence_ref=ref,
                            source_type=snapshot["source_type"],
                            snapshot=snapshot,
                        )
                    )
            db.add(
                ToolExecution(
                    id=uuid.uuid5(self.scope.run_id, f"tool/{call_key}"),
                    investigation_id=self.scope.run_id,
                    call_key=call_key,
                    name=name,
                    request_hash=fingerprint({"name": name, "arguments": arguments}),
                    result=envelope,
                    succeeded="error" not in result,
                )
            )
            append_event(
                db,
                self.scope.run_id,
                f"tool/{call_key}/end",
                "tool.failed" if "error" in result else "tool.completed",
                {
                    "message": f"{name}: "
                    + ("retrieval failed." if "error" in result else "evidence retrieved."),
                    "tool": name,
                    "summary_ref": summary_ref,
                },
            )
        return envelope

    def evidence(self) -> dict[str, EvidenceItem]:
        with self.factory() as db:
            return {
                item.evidence_ref: item
                for item in db.scalars(
                    select(EvidenceItem).where(
                        EvidenceItem.investigation_id == self.scope.run_id,
                    )
                )
            }

    def model(
        self,
        profile: ModelProfile,
        transport: Any,
        call_key: str,
        messages: Sequence[BaseMessage],
        config: RunnableConfig,
        *,
        tools: list[dict[str, Any]] | None = None,
        json_output: bool = False,
    ) -> AIMessage:
        self.guard()
        request_data = {
            "messages": convert_to_openai_messages(list(messages), include_id=False),
            "tools": tools or [],
            "json_output": json_output,
        }
        if len(json.dumps(request_data)) > 150000:
            raise GatewayError(
                "context_too_large",
                "The evidence context is too large. Narrow the investigation scope.",
            )
        request_hash = fingerprint(request_data)
        with self.factory() as db:
            previous = list(
                db.scalars(
                    select(ModelCall)
                    .where(
                        ModelCall.investigation_id == self.scope.run_id,
                        ModelCall.call_key == call_key,
                    )
                    .order_by(ModelCall.attempt)
                )
            )
        for prior in previous:
            if prior.request_hash != request_hash:
                raise GatewayError(
                    "checkpoint_conflict", "Saved model context changed. Start a new investigation."
                )
            if prior.status == "succeeded" and prior.response:
                cached_message = (
                    GatewayChatModel.result(ModelResponse.model_validate(prior.response))
                    .generations[0]
                    .message
                )
                assert isinstance(cached_message, AIMessage)
                return cached_message
        start_attempt = max((prior.attempt for prior in previous), default=0) + 1
        if not profile.api_key.strip():
            raise GatewayError(
                "missing_model_key",
                "Set DEEPSEEK_API_KEY on the backend before starting new model requests.",
            )
        if (
            previous
            and previous[-1].status == "failed"
            and previous[-1].error_code
            not in {
                "provider_timeout",
                "provider_rate_limit",
                "provider_unavailable",
            }
        ):
            raise GatewayError(
                previous[-1].error_code or "provider_error",
                "A saved model request failed. Review configuration and start a new investigation.",
            )

        def observe(
            attempt: int,
            status: str,
            response: ModelResponse | None,
            error: GatewayError | None,
            duration: float,
        ) -> None:
            identifier = uuid.uuid5(self.scope.run_id, f"model/{call_key}/{attempt}")
            with self.factory.begin() as db:
                record = db.get(ModelCall, identifier)
                if record is None:
                    record = ModelCall(
                        id=identifier,
                        investigation_id=self.scope.run_id,
                        call_key=call_key,
                        attempt=attempt,
                        request_hash=request_hash,
                        provider=profile.provider,
                        model=profile.model,
                        status=status,
                    )
                    db.add(record)
                record.status = status
                record.duration_ms = duration * 1000
                record.error_code = error.code if error else None
                if response:
                    record.response = response.model_dump(mode="json")
                    record.input_tokens = response.usage.input_tokens
                    record.output_tokens = response.usage.output_tokens
                    record.total_tokens = response.usage.total_tokens

            if status != "started":
                logging.getLogger(__name__).info(
                    "model_call investigation_id=%s call_id=%s attempt=%s provider=%s "
                    "model=%s status=%s duration_ms=%.1f "
                    "input_tokens=%s output_tokens=%s cost_usd=unknown",
                    self.scope.run_id,
                    identifier,
                    attempt,
                    profile.provider,
                    profile.model,
                    status,
                    duration * 1000,
                    response.usage.input_tokens if response else None,
                    response.usage.output_tokens if response else None,
                )

        remaining = max(0.1, (aware(self.scope.deadline) - utcnow()).total_seconds())
        gateway = LLMGateway(
            profile,
            timeout=min(self.scope.timeout, remaining),
            max_retries=self.scope.retries,
            transport=transport,
            observer=observe,
            start_attempt=start_attempt,
            total_timeout=remaining,
        )
        model = GatewayChatModel(gateway=gateway)
        parameters: dict[str, Any] = {
            "tools": tools or [],
            "json_output": json_output,
            "max_tokens": 3000 if json_output else 2000,
        }
        if json_output:
            from app.agent.public_stream import diagnosis_prefix

            async def consume() -> AIMessage:
                buffer, published = "", ""
                prefix = f"stream/{call_key}/{start_attempt}"
                self.draft("", prefix + "/reset", reset=True)
                async for chunk in model.astream(list(messages), config=config, **parameters):
                    self.guard()
                    if isinstance(chunk.content, str):
                        buffer += chunk.content
                    public = diagnosis_prefix(buffer)
                    if len(public) - len(published) >= 80:
                        self.draft(public, prefix + f"/{len(public)}")
                        published = public
                public = diagnosis_prefix(buffer)
                if public != published:
                    self.draft(public, prefix + f"/{len(public)}")
                return AIMessage(content=buffer)

            result = asyncio.run(consume())
        else:
            result = model.invoke(list(messages), config=config, **parameters)
        self.guard()
        if not isinstance(result, AIMessage):
            raise GatewayError(
                "invalid_model_response", "The model returned an invalid assistant response."
            )
        return result
