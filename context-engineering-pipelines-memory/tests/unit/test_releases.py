from pathlib import Path
import shutil
import pytest

from context_engineering.prompts.releases import ReleaseRegistry

ROOT = Path(__file__).resolve().parents[2]


def test_release_is_immutable_and_old_release_remains_loadable(tmp_path):
    prompts = tmp_path / "templates"
    shutil.copytree(ROOT / "prompts", prompts, ignore=shutil.ignore_patterns("releases"))
    registry = ReleaseRegistry(tmp_path / "manifests", tmp_path / "bundles")
    first = registry.publish(prompts)
    assert registry.publish(prompts) == first
    before = registry.load(first)
    path = prompts / "incident_agent.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "# Second release\n", encoding="utf-8")
    second = registry.publish(prompts)
    assert second != first
    assert registry.load(first)["incident_agent"].reference == before["incident_agent"].reference
    assert registry.load(second)["incident_agent"].reference != before["incident_agent"].reference
    with pytest.raises(ValueError):
        registry.load("../../outside")


def test_release_tampering_is_rejected(tmp_path):
    registry = ReleaseRegistry(tmp_path / "manifests", tmp_path / "bundles")
    release_id = registry.publish(ROOT / "prompts")
    (tmp_path / "bundles" / f"{release_id}.json").write_text("{}")
    with pytest.raises(ValueError, match="integrity"):
        registry.load(release_id)
