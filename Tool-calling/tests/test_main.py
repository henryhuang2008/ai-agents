import main as entrypoint

from agent_app.config import Settings
from langgraph.errors import GraphRecursionError


def test_reports_agent_execution_limit(monkeypatch, capsys):
    settings = Settings(deepseek_api_key="test-key")
    monkeypatch.setattr(entrypoint, "load_settings", lambda: settings)
    monkeypatch.setattr(entrypoint, "build_agent", lambda settings, service: object())

    def fail_stream(*args, **kwargs):
        raise GraphRecursionError("execution limit reached")

    monkeypatch.setattr(entrypoint, "stream_agent", fail_stream)

    result = entrypoint.main()

    assert result == 1
    assert "Agent stopped after reaching its execution limit" in capsys.readouterr().out
