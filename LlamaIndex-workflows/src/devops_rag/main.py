from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI

from devops_rag.config import Settings
from devops_rag.dependencies import query_service_lifespan
from devops_rag.lib.providers import BailianRequestBudget, create_qdrant_client
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.routes.health import router as health_router
from devops_rag.routes.queries import router as query_router
from devops_rag.services.health_service import HealthService


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = cast(Settings, application.state.settings)
    client = create_qdrant_client(settings)
    repository = VectorRepository(client, settings.active_collection)
    application.state.health_service = HealthService(repository)
    budget = cast(BailianRequestBudget | None, application.state.bailian_request_budget)
    try:
        async with query_service_lifespan(settings, repository, budget) as service:
            application.state.query_service = service
            yield
    finally:
        await client.close()


def create_app(
    settings: Settings | None = None,
    *,
    bailian_request_budget: BailianRequestBudget | None = None,
) -> FastAPI:
    application = FastAPI(title="DevOps Incident Resolution Copilot", lifespan=lifespan)
    application.state.settings = settings if settings is not None else Settings()
    application.state.bailian_request_budget = bailian_request_budget
    application.include_router(health_router)
    application.include_router(query_router)
    return application


app = create_app()
