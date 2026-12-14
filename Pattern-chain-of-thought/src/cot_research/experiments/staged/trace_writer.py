"""Readable public audit trails; no provider-internal reasoning is recorded."""
import json
from pathlib import Path


def write_trace(folder: Path, record: dict) -> None:
    lines = [f"# {record['run_id']}", "", f"Status: {record['status']}", "",
             "This audit contains selected evidence, executable calculations, verification checks, and the final answer. It is not a transcript of private model reasoning.", ""]
    for stage in record["stages"]:
        lines += [f"## {stage['name'].title()}", "", f"Status: {stage['status']}", "", "```json",
                  json.dumps(stage.get("output", {}), indent=2, ensure_ascii=False), "```", ""]
        if "executed_calculations" in stage:
            lines += ["Executed in Python:", "", "```json", json.dumps(stage["executed_calculations"], indent=2), "```", ""]
    if record.get("checks"):
        lines += ["## Application checks", ""]
        lines += [f"- {'PASS' if c['passed'] else 'FAIL'}: {c['check']}" for c in record["checks"]]
    if record.get("error"):
        lines += ["", f"Stopped: {record['error']}"]
    destination = folder / "traces" / f"{record['run_id']}.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
