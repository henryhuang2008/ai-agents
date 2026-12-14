"""Readable question reports built entirely from saved prompts and responses."""
import json
from pathlib import Path
from typing import Any

from cot_research.experiments.staged.prompt_loader import TEMPLATES
from cot_research.storage import read_json


def _block(value: Any, language: str = "json") -> list[str]:
    content = value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False, default=str)
    fence = "```"
    while fence in content:
        fence += "`"
    return [f"{fence}{language}", content, fence, ""]


def _content(value: str) -> list[str]:
    try:
        return _block(json.loads(value))
    except (ValueError, TypeError):
        return _block(value, "text")


def _staged_sections(record: dict) -> list[str]:
    lines = ["## Staged prompts, evidence, and results", "",
             "Each stage receives its own saved system prompt and user payload below. "
             "JSON is formatted for readability; the linked JSON record preserves the original strings.", ""]
    for index, stage in enumerate(record["stages"], 1):
        name = stage["name"]
        lines += [f"### {index}. {name.title()} ({TEMPLATES.get(name, name)})", "",
                  f"Status: {stage['status']}", "", "#### Messages sent to the AI", ""]
        for message in stage.get("messages", []):
            lines += [f"##### {message['role'].title()} message", ""]
            lines += _content(message.get("content") or "")
        call = stage.get("call")
        if call:
            lines += ["#### AI response", "", f"- Finish reason: {call['finish_reason']}",
                      f"- Prompt tokens: {call.get('prompt_tokens')}",
                      f"- Completion tokens: {call.get('completion_tokens')}", ""]
            message = call["message"]
            lines += _content(message["content"]) if message.get("content") else _block(message)
        else:
            lines += ["No successful model response was recorded for this stage.", ""]
        if "source_facts" in stage:
            lines += ["#### Selected source facts", ""] + _block(stage["source_facts"])
        if "executed_calculations" in stage:
            lines += ["#### Calculations executed in Python", ""] + _block(stage["executed_calculations"])
            lines += ["Final numeric values:", ""] + _block(stage.get("calculated_values", {}))
    if record.get("checks"):
        lines += ["## Application checks", ""]
        lines += [f"- {'PASS' if check['passed'] else 'FAIL'}: {check['check']}" for check in record["checks"]]
        lines.append("")
    lines += ["This report shows public stage inputs, outputs, and Python calculations. "
              "Custom answers have no benchmark reference score.", ""]
    return lines


def _conversation_sections(record: dict) -> list[str]:
    calls = record.get("calls", [])
    lines = ["## Prompts and supplied evidence", "",
             "These are the saved initial messages sent to the AI. JSON is formatted for readability; "
             "the linked JSON record preserves the original message strings.", ""]
    for index, message in enumerate(record.get("messages", []), 1):
        lines += [f"### Message {index}: {message['role']}", ""]
        lines += _content(message.get("content") or "")

    lines += ["## AI responses and Python calculations", "",
              "Each model call receives the initial messages plus the preceding AI responses and Python tool results shown below.",
              "This report shows public API messages and executed tools. Custom answers have no benchmark reference score.", ""]
    results = {item["call_id"]: item for item in record.get("tool_results", [])}
    for index, call in enumerate(calls, 1):
        lines += [f"### AI response {index}", "", f"- Finish reason: {call['finish_reason']}",
                  f"- Prompt tokens: {call.get('prompt_tokens')}",
                  f"- Completion tokens: {call.get('completion_tokens')}",
                  f"- Latency: {call.get('latency_seconds', 0)} seconds", ""]
        message = call["message"]
        if message.get("content"):
            lines += _content(message["content"])
        for tool in message.get("tool_calls", []):
            lines += [f"#### Requested tool: {tool['function']['name']}", "", "Arguments:", ""]
            lines += _content(tool["function"]["arguments"])
            result = results.get(tool["id"])
            if result is not None:
                lines += ["Python tool response:", ""]
                lines += _block({key: value for key, value in result.items() if key != "call_id"})
            else:
                lines += ["No Python result was recorded for this tool request.", ""]
    if not calls:
        lines += ["No successful model response was recorded. See the status and error above.", ""]
    return lines


def write_question_report(destination: Path, record: dict) -> Path:
    """Render the recorded conversation without requesting another AI answer."""
    calls = record.get("calls", [])
    models = sorted({call["provider_model"] for call in calls})
    lines = ["# Question report", "", "## Question", ""]
    lines += _block(record.get("question", ""), "text")
    lines += [f"- Status: {record['status']}", f"- Company: {record.get('ticker', 'unknown')}",
              f"- Model: {', '.join(models) or 'no successful model response recorded'}",
              f"- AI responses received: {len(calls)}",
              f"- Recorded response cost estimate: US${record.get('estimated_upper_cost_usd', '0')}",
              f"- Cumulative budget usage, including reservations: US${record.get('cumulative_upper_usd', 'not recorded')}",
              f"- [Original JSON record]({destination.with_suffix('.json').name})", "",
              "## Final answer", ""]
    answer = record.get("answer")
    if record["status"] == "completed" and answer:
        lines += [answer["answer"], "", f"Period: {answer['period']}. Unit: {answer['unit']}.", ""]
        if answer.get("values"):
            lines += ["Numeric values:", ""] + _block(answer["values"])
        lines += [f"Citations: {', '.join(answer.get('citations', [])) or 'none'}.", "",
                  f"Limitations: {answer.get('limitations') or 'none stated'}", ""]
    else:
        lines += ["No validated final answer was returned.", ""]
    if record.get("error"):
        lines += ["Error:", ""] + _block(record["error"], "text")

    lines += _staged_sections(record) if "stages" in record else _conversation_sections(record)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination


def report_from_file(answer_path: str | Path) -> Path:
    """Create a Markdown report for an existing answer JSON without model calls."""
    path = Path(answer_path)
    return write_question_report(path.with_suffix(".md"), read_json(path))
