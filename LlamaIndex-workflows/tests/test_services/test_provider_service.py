import pytest

from devops_rag.config import Settings
from devops_rag.dependencies import create_chat_model, create_embeddings
from devops_rag.services.provider_service import ProviderService


@pytest.mark.live
async def test_deepseek_live_response() -> None:
    settings = Settings()
    service = ProviderService(settings.provider_timeout_seconds)
    await service.check_chat(create_chat_model(settings))


@pytest.mark.live
async def test_bailian_live_embedding() -> None:
    settings = Settings()
    service = ProviderService(settings.provider_timeout_seconds)
    dimensions = await service.check_embeddings(create_embeddings(settings))
    assert dimensions > 0
