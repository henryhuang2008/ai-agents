from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import HttpUrl

from devops_rag.config import Settings
from devops_rag.main import create_app
from devops_rag.models.queries import QueryResponse

QUERY_PATH = "/api/v1/queries"


@asynccontextmanager
async def _api_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            timeout=settings.workflow_timeout_seconds + 5,
        ) as client:
            yield client


@pytest.fixture
async def unavailable_client() -> AsyncIterator[AsyncClient]:
    settings = Settings(deepseek_api_key=None, dashscope_api_key=None)
    async with _api_client(settings) as client:
        yield client


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": "   "},
        {"question": "a" * 4001},
        {"question": "Why is my pod pending?", "incident_context": "a" * 8001},
        {"question": "Why is my pod pending?", "kubernetes_version": "invalid"},
        {"question": "Why is my pod pending?", "unexpected": "value"},
    ],
)
async def test_query_validates_request(
    payload: dict[str, str], unavailable_client: AsyncClient
) -> None:
    response = await unavailable_client.post(QUERY_PATH, json=payload, timeout=5)
    assert response.status_code == 422


async def test_query_rejects_malformed_json(unavailable_client: AsyncClient) -> None:
    response = await unavailable_client.post(
        QUERY_PATH,
        content="{",
        headers={"Content-Type": "application/json"},
        timeout=5,
    )
    assert response.status_code == 422


async def test_query_missing_credentials_returns_503(
    unavailable_client: AsyncClient,
) -> None:
    response = await unavailable_client.post(
        QUERY_PATH,
        json={"question": "Why are my pods OOMKilled?"},
        timeout=5,
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "Model provider credentials are missing."}


async def test_query_openapi_contract(unavailable_client: AsyncClient) -> None:
    response = await unavailable_client.get("/openapi.json", timeout=5)
    operation = response.json()["paths"][QUERY_PATH]["post"]
    assert {"200", "422", "500", "502", "503", "504"}.issubset(operation["responses"])
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["$ref"] == "#/components/schemas/QueryResponse"


@pytest.mark.live
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "How do I diagnose Kubernetes pods OOMKilled after a deployment?",
            {"runbook-oomkilled", "k8s-resource-management"},
        ),
        (
            "How do I investigate pods in CrashLoopBackOff?",
            {"runbook-crashloopbackoff", "k8s-pod-lifecycle"},
        ),
        (
            "How do I diagnose Pending pods with FailedScheduling events?",
            {"runbook-pending", "k8s-resource-management"},
        ),
        (
            "How do I investigate ImagePullBackOff errors?",
            {"runbook-imagepullbackoff", "k8s-container-images"},
        ),
        (
            "How do I troubleshoot Service connectivity and DNS in Kubernetes?",
            {"runbook-service-connectivity", "k8s-debug-service"},
        ),
    ],
)
async def test_query_real_incident(question: str, expected: set[str]) -> None:
    settings = Settings()
    async with _api_client(settings) as client:
        response = await client.post(
            QUERY_PATH,
            json={"question": question, "kubernetes_version": "1.35"},
            timeout=settings.workflow_timeout_seconds + 5,
        )
    assert response.status_code == 200
    result = QueryResponse.model_validate_json(response.content)
    assert result.status == "answered" and result.citations
    assert any(citation.document_id in expected for citation in result.citations)
    assert all(f"[{citation.id}]" in result.answer for citation in result.citations)


@pytest.mark.live
async def test_query_real_insufficient_evidence() -> None:
    settings = Settings(max_query_rewrites=0)
    async with _api_client(settings) as client:
        response = await client.post(
            QUERY_PATH,
            json={"question": "How do I bake a chocolate cake?"},
            timeout=settings.workflow_timeout_seconds + 5,
        )
    assert response.status_code == 200
    result = QueryResponse.model_validate_json(response.content)
    assert result.status == "insufficient_evidence" and result.follow_up_questions
    assert not result.citations


@pytest.mark.live
async def test_query_real_upstream_failure_returns_502() -> None:
    settings = Settings(deepseek_model="invalid-model-for-provider-error-test")
    async with _api_client(settings) as client:
        response = await client.post(
            QUERY_PATH,
            json={"question": "How do I diagnose OOMKilled pods?"},
            timeout=settings.workflow_timeout_seconds + 5,
        )
    assert response.status_code == 502
    assert response.json() == {"detail": "Model provider request failed."}


@pytest.mark.live
async def test_query_real_storage_failure_returns_503() -> None:
    settings = Settings(
        qdrant_url=HttpUrl("http://127.0.0.1:1"), qdrant_timeout_seconds=1
    )
    async with _api_client(settings) as client:
        response = await client.post(
            QUERY_PATH,
            json={"question": "Why are my pods Pending?"},
            timeout=settings.workflow_timeout_seconds + 5,
        )
    assert response.status_code == 503
    assert response.json() == {"detail": "Knowledge base unavailable."}
