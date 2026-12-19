import pytest
from fastapi.testclient import TestClient
from pydantic import HttpUrl

from devops_rag.config import Settings
from devops_rag.main import create_app


@pytest.mark.live
def test_health_reports_ready_qdrant() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "qdrant": "ready"}


def test_health_reports_unavailable_qdrant() -> None:
    settings = Settings(
        qdrant_url=HttpUrl("http://127.0.0.1:1"), qdrant_timeout_seconds=1
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "qdrant": "unavailable"}
