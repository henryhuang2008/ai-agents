"""Keep unit tests independent of the operator's environment and secrets."""

import pytest

from context_engineering.config import Settings


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
