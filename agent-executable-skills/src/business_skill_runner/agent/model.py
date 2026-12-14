"""Construct the configured LangChain chat model without selecting a provider by default."""

from business_skill_runner.config import ConfigurationError, RunnerSettings


def create_chat_model(settings: RunnerSettings):
    settings.require_llm()
    from langchain.chat_models import init_chat_model

    options = dict(settings.llm_options)
    if settings.llm_api_key is not None:
        options["api_key"] = settings.llm_api_key.get_secret_value()
    if settings.llm_base_url is not None:
        options["base_url"] = str(settings.llm_base_url)
    try:
        return init_chat_model(
            model=settings.llm_model, model_provider=settings.llm_provider, **options
        )
    except ImportError:
        raise ConfigurationError("Install the LangChain integration package for the configured LLM_PROVIDER.") from None
