from pathlib import Path

import pytest
from pydantic import ValidationError

from context_engineering.prompts.loader import PromptDefinition, load_prompt

ROOT = Path(__file__).resolve().parents[2]


def test_baseline_prompt_renders_data_without_reinterpreting_braces():
    prompt = load_prompt(ROOT / "prompts" / "incident_agent.yaml")
    assert "checkout {untrusted}" in prompt.render({"project_name": "checkout {untrusted}"})
    with pytest.raises(ValueError):
        prompt.render({})
    with pytest.raises(ValueError):
        prompt.render({"project_name": "checkout", "extra": "ignored?"})


@pytest.mark.parametrize("template,variables", [
    ("Investigate {missing}", ["project_name"]),
    ("Inspect {project_name.__class__}", ["project_name"]),
    ("Inspect {project_name!r}", ["project_name"]),
    ("Inspect {project_name}", ["project_name", "project_name"]),
    ("Inspect {project_name", ["project_name"]),
])
def test_invalid_template_contracts_are_rejected(template, variables):
    with pytest.raises(ValidationError):
        PromptDefinition(name="example", version="0.1.0", template=template, required_variables=variables)


def test_hash_tracks_exact_prompt_bytes(tmp_path):
    path = tmp_path / "example.yaml"
    raw = b'name: example\nversion: "0.1.0"\ntemplate: Hello\n'
    path.write_bytes(raw)
    first = load_prompt(path)
    assert load_prompt(path).reference == first.reference
    path.write_bytes(raw + b"# Editorial change\n")
    assert load_prompt(path).reference.content_hash != first.reference.content_hash
