import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import SecretStr

from multi_agent_supervisor.contracts import CaseRequest
from multi_agent_supervisor.settings import Settings


@pytest.fixture
def startup() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "project_main", Path(__file__).resolve().parents[1] / "main.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_startup_without_key_does_not_call_provider(
    startup: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(deepseek_api_key=None, _env_file=None)
    monkeypatch.setattr(startup, "Settings", lambda: settings)

    def unexpected_call(*args: object, **kwargs: object) -> None:
        pytest.fail("Offline startup must not call DeepSeek")

    monkeypatch.setattr(startup, "run_case", unexpected_call)
    with pytest.raises(SystemExit) as error:
        startup.main()
    assert error.value.code == 1
    assert "Set DEEPSEEK_API_KEY" in capsys.readouterr().err


def test_startup_with_key_runs_case_instead_of_diagnostics(
    startup: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(deepseek_api_key=SecretStr("local-test-key"), _env_file=None)
    calls: list[tuple[CaseRequest, Settings]] = []
    monkeypatch.setattr(startup, "Settings", lambda: settings)

    def fake_run_case(
        case: CaseRequest, *, settings: Settings, **kwargs: object
    ) -> SimpleNamespace:
        calls.append((case, settings))
        return SimpleNamespace(
            state=SimpleNamespace(value="awaiting_review"),
            specialists={},
            proposal=SimpleNamespace(
                outcome=SimpleNamespace(value="replacement"), rationale="Demo"
            ),
            policy=SimpleNamespace(
                outcome=SimpleNamespace(value="requires_approval"), reason="Human approval required"
            ),
            model_calls=8,
        )

    monkeypatch.setattr(startup, "run_case", fake_run_case)
    startup.main()
    assert len(calls) == 1 and calls[0][1] is settings
    assert calls[0][0].order_id == "ORD-SYN-1001"
    output = capsys.readouterr().out
    assert "Supervisor recommendation: replacement" in output
    assert "No refund or replacement has been executed" in output
    assert "live DeepSeek checks" not in output
    assert "local-test-key" not in output


def test_failed_investigation_exits_without_exposing_provider_error_details(
    startup: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(deepseek_api_key=SecretStr("local-test-key"), _env_file=None)
    monkeypatch.setattr(startup, "Settings", lambda: settings)

    def failed_check(*args: object, **kwargs: object) -> None:
        raise RuntimeError("sensitive provider details")

    monkeypatch.setattr(startup, "run_case", failed_check)
    with pytest.raises(SystemExit) as error:
        startup.main()
    assert error.value.code == 1
    output = capsys.readouterr()
    assert "RuntimeError" in output.err
    assert "sensitive provider details" not in output.out + output.err
    assert "local-test-key" not in output.out + output.err
