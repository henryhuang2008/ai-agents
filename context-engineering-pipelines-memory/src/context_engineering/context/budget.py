"""Conservative UTF-8 byte bound, not an assumed OpenAI/DeepSeek tokenizer."""

import json


class ContextBudgetError(ValueError):
    pass


def wire_messages(messages):
    result = []
    for message in messages:
        item = {"role": message.type, "content": message.content}
        if getattr(message, "tool_calls", None):
            item["tool_calls"] = message.tool_calls
        if getattr(message, "tool_call_id", None):
            item["tool_call_id"] = message.tool_call_id
        result.append(item)
    return result


def token_bound(messages, tools=None):
    # Byte-level BPE uses at most one token per UTF-8 byte; reserve generous protocol overhead.
    raw = json.dumps({"messages": wire_messages(messages), "tools": tools or []}, ensure_ascii=False, separators=(",", ":"))
    return len(raw.encode("utf-8")) + 512 + 32 * len(messages)


def require_budget(messages, tools, limit):
    estimate = token_bound(messages, tools)
    if estimate > limit:
        raise ContextBudgetError(f"required context bound {estimate} exceeds input budget {limit}; compact history or shorten input")
    return estimate


def compact_schema(schema):
    managed = {"memory_id", "created_at", "updated_at", "verified_at", "observed_at", "expires_at", "superseded_at", "version", "supersedes_id"}
    if isinstance(schema, list):
        return [compact_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {key: compact_schema(value) for key, value in schema.items() if key not in {"title", "description", "default", "examples"}}
    if "properties" in result:
        result["properties"] = {key: value for key, value in result["properties"].items() if key not in managed}
        if "verification_status" in result["properties"]:
            result["properties"]["verification_status"] = {"type": "string", "const": "candidate"}
    return result
