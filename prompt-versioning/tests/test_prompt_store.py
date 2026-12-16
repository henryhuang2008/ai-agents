from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from ticket_assistant.models import ActiveVersions, PromptVersion
from ticket_assistant.prompt_store import (
    PromptStoreError,
    list_versions,
    load_active_prompts,
    load_prompt,
)


def write_prompt(base: Path, prompt_field: str, version: int, **overrides) -> Path:
    data = {
        "field": prompt_field,
        "version": version,
        "created_at": "2026-01-10T09:00:00+08:00",
        "change_note": "Test snapshot",
        "prompt": "Use {{ ticket_text }}",
        "variables": ["ticket_text"],
    }
    data.update(overrides)
    directory = base / prompt_field
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"v{version:03d}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_load_prompt_and_numeric_listing(tmp_path: Path):
    write_prompt(tmp_path, "category", 12)
    write_prompt(tmp_path, "category", 2)
    prompt = load_prompt("category", 12, tmp_path)
    assert isinstance(prompt, PromptVersion)
    assert list_versions("category", tmp_path) == [2, 12]


def test_missing_and_empty_history(tmp_path: Path):
    assert list_versions("priority", tmp_path) == []
    with pytest.raises(PromptStoreError, match="missing prompt file"):
        load_prompt("priority", 1, tmp_path)


def test_duplicate_keys_and_metadata_mismatches(tmp_path: Path):
    directory = tmp_path / "category"
    directory.mkdir()
    path = directory / "v001.yaml"
    path.write_text(
        "field: category\nfield: priority\nversion: 1\n"
        "created_at: '2026-01-10T09:00:00+08:00'\n"
        "change_note: Test\nprompt: '{{ ticket_text }}'\nvariables: [ticket_text]\n",
        encoding="utf-8",
    )
    with pytest.raises(PromptStoreError, match="duplicate YAML mapping key"):
        load_prompt("category", 1, tmp_path)

    write_prompt(tmp_path, "category", 2, field="priority")
    with pytest.raises(PromptStoreError, match="field mismatch"):
        load_prompt("category", 2, tmp_path)


def test_invalid_paths_versions_and_active_snapshot(tmp_path: Path):
    with pytest.raises(PromptStoreError, match="unsupported"):
        load_prompt("../category", 1, tmp_path)
    with pytest.raises(PromptStoreError, match="strict positive"):
        load_prompt("category", True, tmp_path)

    for field, version in (("category", 2), ("priority", 1), ("suggested_reply", 3)):
        write_prompt(tmp_path, field, version)
    (tmp_path / "active.yaml").write_text(
        "fields:\n  category: 2\n  priority: 1\n  suggested_reply: 3\n",
        encoding="utf-8",
    )
    prompts = load_active_prompts(tmp_path)
    assert prompts["category"].version == 2
    assert prompts["priority"].version == 1
    assert prompts["suggested_reply"].version == 3


def test_new_version_preserves_history_and_temp_rollback(tmp_path: Path):
    write_prompt(tmp_path, "category", 1)
    write_prompt(tmp_path, "category", 2)
    write_prompt(tmp_path, "priority", 1)
    write_prompt(tmp_path, "suggested_reply", 3)
    (tmp_path / "active.yaml").write_text(
        "fields:\n  category: 2\n  priority: 1\n  suggested_reply: 3\n",
        encoding="utf-8",
    )
    (tmp_path / "active.yaml").write_text(
        "fields:\n  category: 1\n  priority: 1\n  suggested_reply: 3\n",
        encoding="utf-8",
    )
    loaded = load_active_prompts(tmp_path)
    assert loaded["category"].version == 1
    assert loaded["priority"].version == 1
    assert loaded["suggested_reply"].version == 3
    assert list_versions("category", tmp_path) == [1, 2]


@pytest.mark.parametrize("version", [True, "2", 0, -1])
def test_strict_integer_versions(version):
    with pytest.raises(ValidationError):
        PromptVersion(
            field="category",
            version=version,
            created_at="2026-01-10T09:00:00+08:00",
            change_note="Test",
            prompt="Use {{ ticket_text }}",
            variables=["ticket_text"],
        )
