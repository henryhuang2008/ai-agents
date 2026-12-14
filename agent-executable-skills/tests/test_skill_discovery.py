"""Verify the installed harness discovers the actual skill metadata without a model."""

from pathlib import Path

from deepagents.backends import FilesystemBackend
from deepagents.middleware.skills import SkillsMiddleware


def test_all_three_skills_are_discoverable_without_loading_a_model():
    root = Path(__file__).resolve().parents[1] / "skills"
    middleware = SkillsMiddleware(backend=FilesystemBackend(root_dir=root), sources=["/"])
    state = middleware.before_agent({}, None, {})
    assert not state["skills_load_errors"]
    assert {item["name"] for item in state["skills_metadata"]} == {
        "review-supplier-invoice",
        "review-supplier-onboarding",
        "review-purchase-request",
    }
