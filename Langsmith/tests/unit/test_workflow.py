from pathlib import Path

from support_assistant.config.settings import Settings
from support_assistant.retrieval.index import LocalIndex, deterministic_embed
from support_assistant.tools.subscription import SyntheticTools
from support_assistant.workflows.support import SupportWorkflow


def test_session_history_is_isolated(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    settings = Settings(app_env="test", langsmith_project="support-test", _env_file=None)
    documents = [
        {"id": "billing", "title": "Billing", "policy_version": "2026-01", "text": "Refund duplicate charge billing error"}
    ]
    index = LocalIndex(documents, deterministic_embed, "deterministic-local", 256)
    tools = SyntheticTools(root / "data" / "fixtures" / "customers.json")
    workflow = SupportWorkflow(settings, index, tools, tmp_path)

    workflow.run("refund duplicate charge", "session-a", "user-a")
    workflow.run("what was the plan?", "session-b", "user-b")

    assert len(workflow.load_history("session-a")) == 1
    assert len(workflow.load_history("session-b")) == 1
    assert len(workflow.load_history("session-c")) == 0
