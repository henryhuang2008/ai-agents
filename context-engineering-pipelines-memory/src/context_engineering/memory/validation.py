"""Narrow deterministic promotion policies for the example's diagnostic domain."""

import json
import re

CANONICAL_STEPS = ["read_configuration", "read_connections", "read_logs"]
FACT_FIELDS = {
    "database.pool_size": "pool_size", "database.engine": "database",
    "connections.release_enabled": "release_connections",
}


def reject_secrets(record, secrets=()):
    text = record.model_dump_json()
    if any(value and value in text for value in secrets) or re.search(r"\bsk-[A-Za-z0-9_-]{12,}", text):
        raise ValueError("memory contains a credential-like value")


def diagnostic_payload(event, artifacts):
    if event.kind != "tool_result":
        return None
    data = json.loads(event.content)
    if "artifact" in data:
        return artifacts.read(event.identity, data["artifact"]["artifact_id"])
    return data


def episode_outcome(connections):
    return (f"Observed {connections['active_connections']}/{connections['pool_size']} active connections "
            f"and {connections['timed_out_requests']} timed-out requests. No remediation was performed.")
