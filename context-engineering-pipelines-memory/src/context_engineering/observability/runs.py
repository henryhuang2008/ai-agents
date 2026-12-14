"""Capture each actual LLM input, output, error, usage, and selected context revisions."""

from hashlib import sha256
import json
import re
import time

from psycopg.types.json import Jsonb

from context_engineering.contracts import new_id
from context_engineering.context.budget import require_budget, wire_messages
from context_engineering.storage.postgres import task_key


def redact(value, secrets=()):
    if isinstance(value, list):
        return [redact(item, secrets) for item in value]
    if isinstance(value, dict):
        return {key: ("[REDACTED]" if key.lower() in {"api_key", "password", "access_token", "reasoning_content"} else redact(item, secrets)) for key, item in value.items()}
    if not isinstance(value, str):
        return value
    for secret in secrets:
        if secret:
            value = value.replace(secret, "[REDACTED]")
    value = re.sub(r"\bsk-[A-Za-z0-9_-]{12,}", "[REDACTED]", value)
    return re.sub(r"(?i)Bearer\s+[A-Za-z0-9_.-]+", "Bearer [REDACTED]", value)


class ObservedAdapter:
    def __init__(self, adapter, database, settings, identity, run_id, metadata):
        self.adapter, self.database, self.settings = adapter, database, settings
        self.identity, self.run_id, self.metadata = identity, run_id, metadata
        self.context = {}
        self.secrets = [item.get_secret_value() for item in (settings.deepseek_api_key, settings.database_url) if item]

    @property
    def calls(self):
        return self.adapter.calls

    @property
    def backend(self):
        return self.adapter.backend

    def set_context(self, **values):
        self.context = values

    def mark_validation(self, valid, reason=None):
        if getattr(self, "last_trace_id", None):
            self.database.connection.execute(
                "UPDATE context_memory.call_traces SET metadata=metadata || %s WHERE trace_id=%s",
                (Jsonb({"validation_status": "valid" if valid else "invalid", "validation_reason": reason}), self.last_trace_id),
            )

    def invoke(self, messages, *, purpose, tools=None, json_mode=False):
        trace_id = new_id("trace")
        estimate = require_budget(messages, tools, self.settings.context_input_tokens)
        metadata = {**self.metadata, **self.context, "input_bound": estimate, "backend": self.backend,
                    "json_mode": json_mode, "tools_schema_hash": sha256(json.dumps(tools or [], sort_keys=True).encode()).hexdigest()}
        metadata["output_schema_hash"] = sha256(str(messages[0].content).encode()).hexdigest() if json_mode and messages else None
        payload = {"messages": wire_messages(messages), "tools": tools or []}
        connection = self.database.connection
        connection.execute(
            """INSERT INTO context_memory.call_traces(trace_id,owner_id,project_id,thread_id,task_id,run_id,purpose,status,metadata,request)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'running',%s,%s)""",
            (trace_id, *task_key(self.identity), self.run_id, purpose, Jsonb(redact(metadata, self.secrets)),
             Jsonb(redact(payload, self.secrets)) if self.settings.trace_content_enabled else None),
        )
        self.last_trace_id = trace_id
        started = time.perf_counter()
        try:
            response = self.adapter.invoke(messages, purpose=purpose, tools=tools, json_mode=json_mode)
            usage = dict(response.usage_metadata or {})
            if usage.get("input_tokens", 0) > estimate:
                raise ValueError("provider token usage exceeded the conservative input bound")
            output = {"content": response.content, "tool_calls": response.tool_calls, "invalid_tool_calls": response.invalid_tool_calls}
            connection.execute(
                """UPDATE context_memory.call_traces SET status='completed',response=%s,usage=%s,latency_ms=%s
                WHERE trace_id=%s""",
                (Jsonb(redact(output, self.secrets)) if self.settings.trace_content_enabled else None,
                 Jsonb(usage), (time.perf_counter() - started) * 1000, trace_id),
            )
            return response
        except Exception as error:
            connection.execute(
                "UPDATE context_memory.call_traces SET status='failed',error_type=%s,latency_ms=%s WHERE trace_id=%s",
                (type(error).__name__, (time.perf_counter() - started) * 1000, trace_id),
            )
            raise
