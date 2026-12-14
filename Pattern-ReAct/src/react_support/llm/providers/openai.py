"""Optional OpenAI adapter, loaded only after explicit provider selection."""

from collections.abc import Callable
from typing import cast

from react_support.config import ConfigurationError, Settings
from react_support.llm.providers._common import LangChainTextAdapter, TextClient


def create_adapter(
    settings: Settings, *, client_factory: Callable[..., object] | None = None
) -> LangChainTextAdapter:
    if settings.llm_provider != "openai":
        raise ConfigurationError(
            "Select LLM_PROVIDER=openai before constructing the OpenAI adapter."
        )
    settings.validate_for_chat()
    if client_factory is None:
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ConfigurationError(
                "Install the 'openai' dependency extra with uv before selecting OpenAI."
            ) from None
        client_factory = ChatOpenAI
    kwargs = {
        "model": settings.openai_model,
        "api_key": settings.openai_api_key,
        "timeout": settings.llm_timeout_seconds,
        "max_retries": 0,
        # Leave provider sampling defaults alone; some reasoning models reject temperature=0.
        "temperature": None,
        "streaming": False,
        "disable_streaming": True,
        "use_responses_api": False,
    }
    if settings.openai_base_url is not None:
        kwargs["base_url"] = settings.openai_base_url
    client = client_factory(**kwargs)
    return LangChainTextAdapter(
        provider="openai", model=cast(str, settings.openai_model), client=cast(TextClient, client)
    )
