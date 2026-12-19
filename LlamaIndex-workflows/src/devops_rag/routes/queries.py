from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from devops_rag.dependencies import get_query_service
from devops_rag.lib.providers import ProviderError
from devops_rag.models.queries import QueryErrorResponse, QueryRequest, QueryResponse
from devops_rag.repositories.vector_repository import VectorStorageError
from devops_rag.services.query_service import (
    QueryExecutionError,
    QueryService,
    QueryTimeoutError,
)

router = APIRouter(prefix="/api/v1", tags=["queries"])


def _query_http_error(
    error: QueryExecutionError | VectorStorageError | ProviderError,
) -> HTTPException:
    if isinstance(error, QueryTimeoutError):
        return HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, "Investigation timed out."
        )
    if isinstance(error, VectorStorageError):
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Knowledge base unavailable."
        )
    if isinstance(error, ProviderError):
        return HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Model provider request failed."
        )
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Investigation failed.")


@router.post(
    "/queries",
    response_model=QueryResponse,
    responses={
        500: {"model": QueryErrorResponse, "description": "Investigation failed"},
        502: {"model": QueryErrorResponse, "description": "Model provider failed"},
        503: {"model": QueryErrorResponse, "description": "Dependency unavailable"},
        504: {"model": QueryErrorResponse, "description": "Investigation timed out"},
    },
)
async def query_incident(
    request: QueryRequest,
    service: Annotated[QueryService | None, Depends(get_query_service)],
) -> QueryResponse:
    if service is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Model provider credentials are missing.",
        )
    try:
        return await service.query(request)
    except (QueryExecutionError, VectorStorageError, ProviderError) as error:
        raise _query_http_error(error) from error
