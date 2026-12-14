"""Bounded investigation, read-only diagnostics, and evidence-validated outputs."""

import json
import re
from langgraph.types import Overwrite

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage, message_to_dict, messages_from_dict

from context_engineering.contracts import Scope, SourceReference, new_id, stable_id
from context_engineering.history.models import HistoryEvent
from context_engineering.llm.deepseek import validated_json
from context_engineering.memory.models import IncidentReport, MemoryExtraction, MemoryQuery
from context_engineering.context.assembler import assemble_agent, complete_groups, conflicts_with_current
from context_engineering.context.budget import token_bound
from context_engineering.context.summarizer import summarize_events


class InvestigationError(RuntimeError):
    pass


class InvestigationNodes:
    def __init__(self, foundation, adapter, diagnostics, *, persistence=None):
        self.foundation = foundation
        self.settings = foundation.settings
        self.adapter = adapter
        self.diagnostics = diagnostics
        self.persistence = persistence

    def event_id(self, state, key):
        return stable_id("evt", state["identity"], key)

    def trace_context(self, state, purpose, *, memories=None):
        if hasattr(self.adapter, "set_context"):
            source_ids = [item["source"]["source_id"] for item in state.get("observations", [])]
            if purpose == "investigation":
                message_ids = {message.id for message in state["messages"]}
                source_ids = []
                for event in self.persistence.history.list_thread(state["identity"]):
                    message_id = event.data.get("message", {}).get("data", {}).get("id")
                    tool_message_id = stable_id("msg", event.identity, event.tool_call_id) if event.kind == "tool_result" else None
                    if event.event_id in message_ids or (message_id is not None and message_id in message_ids) or (tool_message_id is not None and tool_message_id in message_ids):
                        source_ids.append(event.event_id)
            self.adapter.set_context(
                prompt=state["prompt_references"][{"investigation": "incident_agent", "report": "incident_report",
                    "extraction": "memory_extractor", "summary": "conversation_summary"}[purpose]].model_dump(),
                memory_ids=[record.memory_id for record in memories or []],
                memory_revisions={record.memory_id: record.version for record in memories or []},
                summary_coverage=[state["summary"].first_sequence, state["summary"].last_sequence],
                source_event_ids=source_ids,
                memory_source_ids=[source.source_id for record in memories or [] for source in record.sources],
            )

    def selected_memories(self, state):
        if not self.persistence or not getattr(self.persistence, "memory", None) or not state.get("memory_enabled", False):
            return []
        keywords = [word for word in re.findall(r"[A-Za-z0-9_]+", state["goal"]) if len(word) > 3]
        scope = Scope(owner_id=state["identity"].owner_id, project_id=state["identity"].project_id)
        preferences = self.persistence.memory.preferences(scope)
        if not keywords:
            return preferences[:self.settings.memory_result_limit]
        query = MemoryQuery(
            scope=scope,
            keywords=keywords,
            limit=self.settings.memory_result_limit,
        )
        records = preferences + self.persistence.memory.retrieve(query)
        selected = {record.memory_id: record for record in records
                    if not conflicts_with_current(record, state.get("observations", []))}
        return list(selected.values())[:self.settings.memory_result_limit]

    def prepare_context(self, state):
        messages = state["messages"]
        summary = state["summary"]
        current_user = next(event for event in state["events"] if event.kind == "user")
        cutoff = current_user.sequence - 1
        needs_summary = (token_bound(messages) >= self.settings.summary_trigger_tokens
                         or len(messages) > self.settings.recent_message_limit)
        updates = {}
        if needs_summary and cutoff > (summary.last_sequence or 0):
            key = f"summary:{cutoff}"
            saved = self.saved_event(state, key)
            if saved:
                summary = ConversationSummary.model_validate_json(saved.content)
            else:
                events = [event for event in self.persistence.history.list_thread(state["identity"])
                          if (summary.last_sequence or 0) < event.sequence <= cutoff]
                self.trace_context(state, "summary")
                summary = summarize_events(self.adapter, self.foundation.prompts["conversation_summary"],
                    state["identity"], summary, events, state["constraints"], self.settings.summary_max_bytes,
                    self.settings.max_structured_repairs)
                saved = self.event(state, "task_transition", key=key, content=summary.model_dump_json(), data={"purpose": "summary"})
            updates["events"] = [saved]
        if summary.last_sequence is not None and summary.last_sequence >= cutoff and cutoff > 0:
            # Completed earlier tasks form a complete protocol prefix. Never split current tool pairs.
            index = next(index for index, message in enumerate(messages) if message.id == current_user.event_id)
            prefix = [message for message in messages[:index] if not isinstance(message, SystemMessage)]
            complete_groups(prefix)
            messages = [message for message in messages[:index] if isinstance(message, SystemMessage)] + messages[index:]
            updates["messages"] = Overwrite(messages)
        temporary = {**state, "messages": messages, "summary": summary}
        memories = self.selected_memories(temporary)
        _, memories, _ = assemble_agent(temporary, memories, self.diagnostics.definitions(), self.settings.context_input_tokens)
        updates.update(summary=summary, selected_memory_ids=[record.memory_id for record in memories],
                       memory_revisions={record.memory_id: record.version for record in memories})
        return updates

    def saved_event(self, state, key):
        return self.persistence.history.get(state["identity"], self.event_id(state, key)) if self.persistence else None

    def event(self, state, kind, *, offset=0, key=None, **values):
        event = HistoryEvent(
            event_id=self.event_id(state, key) if key else new_id("evt"),
            identity=state["identity"], run_id=state["run_id"],
            sequence=len(state["events"]) + offset + 1, kind=kind, **values,
        )
        return self.persistence.history.record(event) if self.persistence else event

    def agent(self, state):
        key = f"agent:{state['tool_rounds']}"
        saved = self.saved_event(state, key)
        messages = state["messages"]
        if state.get("workflow_version") == "4.0.0":
            messages, memories, _ = assemble_agent(state, self.selected_memories(state), self.diagnostics.definitions(), self.settings.context_input_tokens)
            self.trace_context(state, "investigation", memories=memories)
        response = messages_from_dict([saved.data["message"]])[0] if saved else self.adapter.invoke(
            messages, purpose="investigation", tools=self.diagnostics.definitions(),
        )
        response.id = self.event_id(state, key)
        if response.invalid_tool_calls:
            raise InvestigationError("model returned malformed tool calls; nothing executed")
        if len(response.tool_calls) > self.settings.max_tool_calls_per_round:
            raise InvestigationError("model exceeded the per-round tool-call limit")
        ids = [call.get("id") for call in response.tool_calls]
        if any(not value for value in ids) or len(set(ids)) != len(ids):
            raise InvestigationError("tool calls require distinct non-empty IDs")
        return {
            "messages": [response], "tool_rounds": state["tool_rounds"] + 1,
            "events": [saved or self.event(state, "assistant", key=key, content=response.text,
                                  data={"tool_calls": response.tool_calls, "message": message_to_dict(response)})],
        }

    def route(self, state):
        response = state["messages"][-1]
        if not isinstance(response, AIMessage):
            raise InvestigationError("expected an assistant response")
        missing = self.diagnostics.REQUIRED - set(state.get("successful_tools", []))
        if response.tool_calls:
            if state["tool_rounds"] >= self.settings.max_tool_rounds:
                raise InvestigationError("investigation tool-round limit reached")
            return "tools"
        if missing:
            if state["tool_rounds"] >= self.settings.max_tool_rounds:
                raise InvestigationError("required diagnostic evidence was not collected")
            return "request_evidence"
        return "report"

    def request_evidence(self, state):
        missing = sorted(self.diagnostics.REQUIRED - set(state.get("successful_tools", [])))
        content = "Collect the missing read-only diagnostics before concluding: " + ", ".join(missing)
        key = f"reminder:{state['tool_rounds']}"
        return {"messages": [HumanMessage(content=content, id=self.event_id(state, key))],
                "events": [self.saved_event(state, key) or self.event(state, "task_transition", key=key, content=content)]}

    def tools(self, state):
        messages, events, observations, references, successes = [], [], [], [], []
        artifacts = list(state.get("artifacts", []))
        for call in state["messages"][-1].tool_calls:
            self.diagnostics.validate(call["name"], call["args"])
        for call in state["messages"][-1].tool_calls:
            if self.persistence:
                outcome = self.persistence.operations.execute(
                    state["identity"], state["run_id"], call["id"], call["name"], call["args"],
                    self.diagnostics.target_id, lambda _id: self.diagnostics.execute(call["name"], call["args"]),
                    read_only=True,
                )
                events.extend(outcome.events)
                observations.append(outcome.observation)
                references.append(SourceReference.model_validate(outcome.observation["source"]))
                references.append(SourceReference(kind="artifact", source_id=outcome.artifact.artifact_id))
                if outcome.artifact.artifact_id not in {item.artifact_id for item in artifacts}:
                    artifacts.append(outcome.artifact)
                successes.append(call["name"])
                messages.append(ToolMessage(
                    content=json.dumps(outcome.observation), tool_call_id=call["id"],
                    id=stable_id("msg", state["identity"], call["id"]),
                ))
                continue
            # No dynamic code, SQL, or URL dispatch: the registry validates name/arguments.
            result = self.diagnostics.execute(call["name"], call["args"])
            operation_id = new_id("op")
            events.append(self.event(
                state, "tool_call", offset=len(events), tool_call_id=call["id"],
                operation_id=operation_id, data={"name": call["name"], "arguments": call["args"]},
            ))
            event = self.event(
                state, "tool_result", offset=len(events), tool_call_id=call["id"],
                operation_id=operation_id, content=json.dumps(result), data={"name": call["name"]},
            )
            events.append(event)
            source = SourceReference(kind="event", source_id=event.event_id)
            observation = {"tool": call["name"], "source": source.model_dump(), "data": result}
            observations.append(observation)
            references.append(source)
            successes.append(call["name"])
            messages.append(ToolMessage(content=json.dumps(observation), tool_call_id=call["id"]))
        return {
            "messages": messages, "events": events, "observations": observations,
            "evidence": state.get("evidence", []) + references, "successful_tools": successes,
            "completed_steps": sorted(set(state.get("completed_steps", []) + successes)),
            "artifacts": artifacts,
        }

    def output_messages(self, state, prompt_name):
        prompt = self.foundation.prompts[prompt_name]
        return [
            SystemMessage(content=prompt.render({"project_name": state["identity"].project_id})),
            HumanMessage(content=json.dumps({
                "identity": state["identity"].model_dump(), "request": state["goal"],
                "constraints": state["constraints"], "observations": state["observations"],
            })),
        ]

    def validate_sources(self, state, sources):
        allowed = {(source.kind, source.source_id) for source in state["evidence"]}
        if any((source.kind, source.source_id) not in allowed for source in sources):
            raise ValueError("output cites an unknown or non-diagnostic source")

    def report(self, state):
        self.trace_context(state, "report")
        def validate(report):
            if report.identity != state["identity"]:
                raise ValueError("report task identity changed")
            for finding in report.findings:
                self.validate_sources(state, finding.sources)
            if report.outcome == "resolved":
                pools = [item["data"] for item in state["observations"] if item["tool"] == "read_connections"]
                if not pools or pools[-1].get("available_connections", 0) == 0:
                    raise ValueError("current pool evidence does not support resolution")

        saved = self.saved_event(state, "report")
        report = IncidentReport.model_validate_json(saved.content) if saved else validated_json(
            self.adapter, self.output_messages(state, "incident_report"), IncidentReport,
            purpose="report", max_repairs=self.settings.max_structured_repairs, validate=validate,
        )
        validate(report)
        event = saved or self.event(state, "assistant", key="report", content=report.model_dump_json(), data={"purpose": "report"})
        return {
            "report": report, "findings": [item.statement for item in report.findings],
            "messages": [AIMessage(id=event.event_id, content=report.model_dump_json())],
            "completed_steps": state["completed_steps"] + ["report"], "pending_steps": ["extract_candidates"],
            "events": [event],
        }

    def extract(self, state):
        self.trace_context(state, "extraction")
        def validate(extraction):
            if extraction.identity != state["identity"]:
                raise ValueError("extraction task identity changed")
            for candidate in extraction.candidates:
                self.validate_sources(state, candidate.sources)

        saved = self.saved_event(state, "extraction")
        extraction = MemoryExtraction.model_validate_json(saved.content) if saved else validated_json(
            self.adapter, self.output_messages(state, "memory_extractor"), MemoryExtraction,
            purpose="extraction", max_repairs=self.settings.max_structured_repairs, validate=validate,
        )
        validate(extraction)
        return {
            "extraction": extraction, "status": "completed", "pending_steps": [],
            "completed_steps": state["completed_steps"] + ["extract_candidates"],
            "events": [saved or self.event(state, "assistant", key="extraction", content=extraction.model_dump_json(), data={"purpose": "extraction"})],
        }

    def persist_memory(self, state):
        ids = self.persistence.memory.finalize(state) if state.get("memory_enabled", True) else []
        key = "memory_saved"
        return {"saved_memory_ids": ids, "events": [self.saved_event(state, key) or self.event(
            state, "task_transition", key=key, content=json.dumps({"saved_memory_ids": ids}))]}
