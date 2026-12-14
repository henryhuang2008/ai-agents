import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from email_rewriter.core.settings import load_keys, load_settings
from email_rewriter.integrations.litellm_router import ProviderUnavailable, build_router
from email_rewriter.workflow import rewrite_draft


def _mock_http(
    monkeypatch: pytest.MonkeyPatch,
    respond: Callable[[httpx.Request], httpx.Response],
) -> None:
    async def respond_async(
        _client: httpx.AsyncClient, request: httpx.Request, **_kwargs: object
    ) -> httpx.Response:
        return respond(request)

    monkeypatch.setattr(
        httpx.Client, "send", lambda _client, request, **_kwargs: respond(request)
    )
    monkeypatch.setattr(httpx.AsyncClient, "send", respond_async)


def _chat_reply(request: httpx.Request, model: str, text: str) -> httpx.Response:
    return httpx.Response(
        200,
        request=request,
        json={
            "id": "test-completion",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": text},
                }
            ],
            "usage": {"prompt_tokens": 50, "completion_tokens": 16, "total_tokens": 66},
        },
    )


@pytest.mark.parametrize(
    ("primary_timeout", "has_backup_key", "backup_provider"),
    [
        (False, True, "groq"),
        (True, True, "groq"),
        (True, False, "groq"),
        (True, True, "openai"),
    ],
)
def test_router_routes_redacted_request_and_logs_cost(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    primary_timeout: bool,
    has_backup_key: bool,
    backup_provider: str,
) -> None:
    requests: list[tuple[str, str]] = []
    original = (
        "Can we move the meeting? Reply to alex@example.com or call +1 415 555 0132."
    )
    masked = "Can we move the meeting? Reply to [EMAIL] or call [PHONE]."
    backup_host = f"api.{backup_provider}.com"
    backup_env = f"{backup_provider.upper()}_API_KEY"

    def respond(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        assert host in {"api.deepseek.com", backup_host}
        expected_key = (
            "test-deepseek-key" if host == "api.deepseek.com" else "test-backup-key"
        )
        assert request.headers["Authorization"] == f"Bearer {expected_key}"
        payload = json.loads(request.content)
        messages = payload["messages"]
        requests.append((host, messages[-1]["content"]))
        if primary_timeout and host == "api.deepseek.com":
            raise httpx.ReadTimeout("controlled timeout", request=request)
        return _chat_reply(
            request,
            payload["model"],
            "Could we reschedule? Please reply to [EMAIL] or call [PHONE].",
        )

    _mock_http(monkeypatch, respond)
    config = tmp_path / "config.yaml"
    default_config = Path(__file__).resolve().parents[1] / "config.yaml"
    config_text = (
        default_config.read_text(encoding="utf-8")
        .replace("rewrite-email-groq", "yaml-backup")
        .replace("rewrite-email", "yaml-primary")
        .replace("id: groq", "id: yaml-backup-deployment")
        .replace("num_retries: 1", "num_retries: 0")
    )
    if backup_provider == "openai":
        config_text = config_text.replace(
            "groq/qwen/qwen3.8-27b", "gpt-4o-mini"
        ).replace("GROQ_API_KEY", backup_env)
    config.write_text(config_text, encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.delenv(backup_env, raising=False)
    if has_backup_key:
        monkeypatch.setenv(backup_env, "test-backup-key")
    settings = load_settings(config)
    rewriter = build_router(settings, load_keys(settings))

    if not has_backup_key:
        with pytest.raises(ProviderUnavailable):
            rewrite_draft(original, settings, rewriter.complete)
        assert requests == [("api.deepseek.com", masked)]
        return

    result = rewrite_draft(original, settings, rewriter.complete)

    expected = [("api.deepseek.com", masked)]
    if primary_timeout:
        expected.append((backup_host, masked))
    assert requests == expected
    assert result.used_fallback is primary_timeout
    resolved_alias = "yaml-backup" if primary_timeout else "yaml-primary"
    assert result.model == next(
        item.model for item in settings.deployments if item.name == resolved_alias
    )
    assert result.text.startswith("Could we reschedule?")
    assert result.input_tokens == 50
    assert result.output_tokens == 16
    assert result.estimated_cost_usd is not None and result.estimated_cost_usd > 0


@pytest.mark.parametrize("enabled", [False, True])
def test_reuses_identical_redacted_requests_only_when_enabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, enabled: bool
) -> None:
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    monkeypatch.setattr(litellm, "cache", None)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    default_config = Path(__file__).resolve().parents[1] / "config.yaml"
    config = tmp_path / "config.yaml"
    config.write_text(
        default_config.read_text(encoding="utf-8").replace(
            "cache_responses: false", f"cache_responses: {str(enabled).lower()}"
        ),
        encoding="utf-8",
    )
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deepseek.com"
        payload = json.loads(request.content)
        requests.append(payload["messages"][-1]["content"])
        return _chat_reply(request, payload["model"], "Please contact me at [EMAIL].")

    _mock_http(monkeypatch, respond)
    settings = load_settings(config)
    router = build_router(settings, load_keys(settings))

    draft = "Contact alex@example.com."
    first = rewrite_draft(draft, settings, router.complete)
    second = rewrite_draft(draft, settings, router.complete)
    different = rewrite_draft(
        "Please email alex@example.com.", settings, router.complete
    )

    assert first.text == second.text
    assert not first.cache_hit and not different.cache_hit
    assert second.cache_hit is enabled
    assert first.estimated_cost_usd is not None and first.estimated_cost_usd > 0
    assert second.estimated_cost_usd == (0.0 if enabled else first.estimated_cost_usd)
    repeated = ["Contact [EMAIL]."] * (1 if enabled else 2)
    assert requests == [*repeated, "Please email [EMAIL]."]


def test_routes_keyless_tagged_local_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        """\
alias: local-rewrite
model_list:
  - model_name: local-rewrite
    litellm_params:
      model: ollama_chat/llama3.2:latest
      api_base: http://127.0.0.1:11434
router_settings:
  timeout: 10
  num_retries: 0
redaction:
  email_placeholder: "[EMAIL]"
  phone_placeholder: "[PHONE]"
""",
        encoding="utf-8",
    )
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        assert "Authorization" not in request.headers
        payload = json.loads(request.content)
        assert payload["model"] == "llama3.2:latest"
        return httpx.Response(
            200,
            request=request,
            json={
                "model": payload["model"],
                "done": True,
                "message": {"role": "assistant", "content": "Could we reschedule?"},
            },
        )

    _mock_http(monkeypatch, respond)
    settings = load_settings(config)
    keys = load_keys(settings)
    assert not keys.values and not keys.missing
    rewriter = build_router(settings, keys)
    result = rewrite_draft("Move the meeting?", settings, rewriter.complete)
    assert requests == ["http://127.0.0.1:11434/api/chat"]
    assert result.text == "Could we reschedule?"
    assert not result.used_fallback
