import os

from langsmith import traceable

from support_assistant.config.settings import Settings


def configure_tracing(settings: Settings) -> None:
    os.environ["LANGCHAIN_TRACING_V2"] = "true" if settings.langsmith_tracing else "false"
    os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project_for_environment
    if settings.langsmith_api_key:
        os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    if settings.langsmith_endpoint:
        os.environ["LANGCHAIN_ENDPOINT"] = settings.langsmith_endpoint


def traced(name: str, run_type: str = "chain"):
    def decorator(function):
        return traceable(name=name, run_type=run_type)(function)

    return decorator
