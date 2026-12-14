from dataclasses import dataclass, field

from app.core.config import Settings
from app.llm.errors import GatewayError


@dataclass(frozen=True)
class ModelProfile:
    provider: str
    model: str
    base_url: str
    tool_calling: bool = True
    streaming: bool = True
    json_output: bool = True
    api_key: str = field(default="", repr=False, compare=False)


def resolve_model(
    settings: Settings,
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    require_key: bool = True,
) -> ModelProfile:
    selected_provider = provider or settings.llm_provider
    selected_model = model or settings.llm_model
    # Additional providers/models must be registered and capability-tested before enabling.
    if selected_provider != "deepseek" or selected_model != "deepseek/deepseek-chat":
        raise GatewayError(
            "unsupported_model",
            "This provider/model is not enabled. Select the registered DeepSeek chat model.",
        )
    endpoint = base_url or settings.deepseek_base_url
    if base_url and base_url != settings.deepseek_base_url:
        raise GatewayError(
            "endpoint_changed",
            "Provider endpoint changed. Restore the saved configuration before resuming.",
        )
    key = settings.deepseek_api_key.get_secret_value()
    if require_key and not key.strip():
        raise GatewayError(
            "missing_model_key",
            "Set DEEPSEEK_API_KEY in the backend .env and restart the API and worker.",
        )
    return ModelProfile(selected_provider, selected_model, endpoint, api_key=key)
