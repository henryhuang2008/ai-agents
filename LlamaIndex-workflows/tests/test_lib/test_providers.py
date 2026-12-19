import pytest

from devops_rag.config import Settings
from devops_rag.lib.providers import (
    MissingProviderKeyError,
    create_chat_model,
    create_embeddings,
)


def test_chat_requires_configured_key() -> None:
    settings = Settings(deepseek_api_key=None)
    with pytest.raises(MissingProviderKeyError, match="DEEPSEEK_API_KEY"):
        create_chat_model(settings)


def test_embeddings_require_configured_key() -> None:
    settings = Settings(dashscope_api_key=None)
    with pytest.raises(MissingProviderKeyError, match="DASHSCOPE_API_KEY"):
        create_embeddings(settings)
