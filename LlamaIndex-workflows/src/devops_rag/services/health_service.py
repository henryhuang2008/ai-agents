from devops_rag.models.health import HealthResponse
from devops_rag.repositories.vector_repository import VectorRepository


class HealthService:
    def __init__(self, repository: VectorRepository) -> None:
        self._repository = repository

    async def check_readiness(self) -> HealthResponse:
        if await self._repository.is_ready():
            return HealthResponse(status="ready", qdrant="ready")
        return HealthResponse(status="unavailable", qdrant="unavailable")
