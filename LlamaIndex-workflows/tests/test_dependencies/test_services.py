from devops_rag.config import Settings
from devops_rag.dependencies.services import query_service_lifespan
from devops_rag.lib.providers import create_qdrant_client
from devops_rag.repositories.vector_repository import VectorRepository


async def test_missing_keys_leave_query_service_unavailable() -> None:
    settings = Settings(deepseek_api_key=None, dashscope_api_key=None)
    client = create_qdrant_client(settings)
    try:
        repository = VectorRepository(client, settings.active_collection)
        async with query_service_lifespan(settings, repository) as service:
            assert service is None
    finally:
        await client.close()
