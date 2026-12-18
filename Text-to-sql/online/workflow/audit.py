"""Small local redacted request log for the standalone application."""

import json
from pathlib import Path


def append_audit(path: Path, trace: dict, result: dict) -> None:
    record = {
        **trace,
        "outcome": result["status"],
        "returned_rows": len(result.get("rows", [])),
        "result_bytes": result.get("data_bytes"),
        "truncated": result.get("truncated", False),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")
