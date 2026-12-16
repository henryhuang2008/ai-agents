import json
import time
from pathlib import Path
from typing import Any


class AuditSink:
    def __init__(self, path: str = "runtime/audit.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: str, request_id: str, rule_id: str = "ALLOW", **details: Any) -> None:
        record = {
            "timestamp": time.time(),
            "event": event,
            "request_id": request_id,
            "rule_id": rule_id,
            "policy_version": "v1",
            **details,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
