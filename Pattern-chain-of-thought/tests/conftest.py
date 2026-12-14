import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate_configuration(monkeypatch):
    names = [
        "LLM_PROVIDER",
        "LLM_PAID_CALLS_ENABLED",
        "LLM_BUDGET_USD",
        "DEEPSEEK_THINKING",
        "EXPERIMENT_CONFIG",
    ]
    names += [
        f"{provider}_{suffix}"
        for provider in ("DEEPSEEK", "OPENAI")
        for suffix in ("API_KEY", "BASE_URL", "MODEL")
    ]
    for name in names:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def config():
    return json.loads(
        (Path(__file__).parents[1] / "config/experiment.json").read_text()
    )
