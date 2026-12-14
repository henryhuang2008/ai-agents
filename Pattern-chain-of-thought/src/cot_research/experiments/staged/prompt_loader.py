"""Load visible prompt files and build stage-specific message payloads."""
import json
from pathlib import Path

from pydantic import BaseModel

from cot_research.config import ConfigurationError

TEMPLATES = {"evidence": "01-evidence.md", "calculate": "02-calculate.md",
             "verify": "03-verify.md", "answer": "04-answer.md"}


def load_templates(root: Path) -> dict[str, str]:
    result = {}
    for stage, filename in TEMPLATES.items():
        path = root / "prompts/staged" / filename
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            raise ConfigurationError(f"Required staged prompt is missing or empty: {filename}")
        result[stage] = path.read_text(encoding="utf-8").strip()
    return result


def stage_messages(stage: str, payload: dict, output_model: type[BaseModel], templates: dict[str, str]) -> list[dict]:
    return [{"role": "system", "content": templates[stage]},
            {"role": "user", "content": json.dumps({**payload, "output_schema": output_model.model_json_schema()},
                                                     separators=(",", ":"), default=str)}]
