from langchain_deepseek import ChatDeepSeek

from multi_agent_supervisor.settings import Settings


class MissingCredentialsError(RuntimeError):
    """Raised when a provider model is requested without credentials."""


def create_chat_model(settings: Settings | None = None) -> ChatDeepSeek:
    """Build the shared LangChain DeepSeek chat model from validated settings."""
    resolved_settings = settings or Settings()
    if (
        resolved_settings.deepseek_api_key is None
        or not resolved_settings.deepseek_api_key.get_secret_value().strip()
    ):
        raise MissingCredentialsError(
            "DEEPSEEK_API_KEY is required to make DeepSeek model requests."
        )

    return ChatDeepSeek(
        model=resolved_settings.model_alias,
        api_key=resolved_settings.deepseek_api_key,
        timeout=resolved_settings.request_timeout,
        max_retries=resolved_settings.max_retries,
    )
