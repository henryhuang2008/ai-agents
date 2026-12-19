from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from devops_rag.dependencies import get_health_service
from devops_rag.models.health import HealthResponse
from devops_rag.services.health_service import HealthService

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def health(
    response: Response,
    service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthResponse:
    readiness = await service.check_readiness()
    if readiness.status == "unavailable":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness
