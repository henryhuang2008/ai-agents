from pathlib import Path

import pytest

import main
from email_rewriter import workflow
from email_rewriter.core.redaction import redact_draft
from email_rewriter.core.settings import (
    ConfigurationError,
    Settings,
    load_keys,
    load_settings,
)
from email_rewriter.integrations.litellm_router import ProviderUnavailable, RoutedReply
from email_rewriter.workflow import RewriteUnavailable, rewrite_draft

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


@pytest.fixture
def settings() -> Settings:
    return load_settings(_CONFIG_PATH)


def test_masks_supported_contacts_and_keeps_date(settings: Settings) -> None:
    draft = "2026-12-13: hello@example.com, +1 (415) 555-0132, or 电话13800138000."
    assert (
        redact_draft(draft, settings) == "2026-12-13: [EMAIL], [PHONE], or 电话[PHONE]."
    )


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("[rewrite-email-groq]", "[missing-alias]", "Fallback targets"),
        ("os.environ/GROQ_API_KEY", "fake-inline-key", "os.environ/VARIABLE"),
    ],
)
def test_configuration_rejects_invalid_routes_and_inline_keys(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        _CONFIG_PATH.read_text(encoding="utf-8").replace(old, new),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match=message):
        load_settings(config)


def test_primary_key_required_and_fallback_optional(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY"):
        load_keys(settings)

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    keys = load_keys(settings)
    assert keys.missing == ("GROQ_API_KEY",)
    assert set(keys.values) == {"DEEPSEEK_API_KEY"}
    assert "test-deepseek-key" not in repr(keys)


def test_builds_langchain_messages_with_redacted_draft(settings: Settings) -> None:
    def complete(messages: list[dict[str, str]]) -> RoutedReply:
        assert messages[0]["role"] == "system"
        assert "original language" in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "Contact me at [EMAIL]."}
        return RoutedReply("Please contact me at [EMAIL].", "deepseek/mock", False)

    result = rewrite_draft("Contact me at alex@example.com.", settings, complete)
    assert result.text == "Please contact me at [EMAIL]."


@pytest.mark.parametrize("reply", ["", "Please contact me."])
def test_rejects_empty_output_or_missing_placeholder(
    settings: Settings, reply: str
) -> None:
    with pytest.raises(RewriteUnavailable):
        rewrite_draft(
            "Contact alex@example.com.",
            settings,
            lambda _: RoutedReply(reply, "deepseek/mock", False),
        )


def test_redaction_error_prevents_model_call(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_redaction(_draft: str, _settings: Settings) -> str:
        raise ValueError("original text must not be sent")

    def reject_call(_messages: list[dict[str, str]]) -> RoutedReply:
        pytest.fail("Model called after a redaction failure")

    monkeypatch.setattr(workflow, "redact_draft", fail_redaction)
    with pytest.raises(RewriteUnavailable, match="Redaction failed"):
        rewrite_draft("Contact alex@example.com.", settings, reject_call)


def test_entry_point_returns_only_result_on_stdout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    class FakeRouter:
        def complete(self, messages: list[dict[str, str]]) -> RoutedReply:
            assert messages[1]["content"] == "Move the meeting?"
            return RoutedReply(
                "Could we reschedule?", "deepseek/test", False, 9, 5, 0.00001
            )

    monkeypatch.setattr(main, "build_router", lambda *_: FakeRouter())
    monkeypatch.setattr(main, "DRAFT", "Move the meeting?")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    with caplog.at_level("INFO", logger="email_rewriter"):
        assert main.main() == 0

    output = capsys.readouterr()
    assert output.out == "Could we reschedule?\n"
    assert not output.err
    assert "input_tokens=9 output_tokens=5 estimated_cost_usd=1e-05" in caplog.text
    assert "Move the meeting" not in caplog.text
    assert "Could we reschedule" not in caplog.text


def test_entry_point_hides_provider_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class FailingRouter:
        def complete(self, _messages: list[dict[str, str]]) -> RoutedReply:
            raise ProviderUnavailable("Timeout") from RuntimeError(
                "provider body and key"
            )

    monkeypatch.setattr(main, "build_router", lambda *_: FailingRouter())
    monkeypatch.setattr(main, "DRAFT", "Move the meeting?")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    assert main.main() == 1
    output = capsys.readouterr()
    assert not output.out
    assert "Rewrite unavailable" in output.err
    assert "provider body and key" not in output.err
