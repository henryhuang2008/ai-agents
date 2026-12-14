"""Opt-in check against the running API, real database, broker, and worker."""

import os
import time

import httpx

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    with httpx.Client(
        base_url=f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}",
        timeout=10,
        headers={"Origin": settings.frontend_origin},
    ) as client:
        client.get("/api/health/ready").raise_for_status()
        response = client.post(
            "/api/auth/login",
            json={
                "email": settings.demo_email,
                "password": settings.demo_password.get_secret_value(),
            },
        )
        response.raise_for_status()
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        response = client.post(
            "/api/investigations",
            json={
                "prompt": "Verify the Stage 1 API, database, queue, and worker connection.",
            },
        )
        response.raise_for_status()
        record = response.json()
        investigation_id = record["id"]
        for _ in range(30):
            response = client.get(f"/api/investigations/{investigation_id}")
            response.raise_for_status()
            record = response.json()
            if record["status"] == "completed":
                break
            time.sleep(1)
        assert record["status"] == "completed", "Worker did not complete within 30 seconds"
        assert "not an AI diagnosis" in record["result"]
        events = client.get(f"/api/investigations/{investigation_id}/events")
        events.raise_for_status()
        assert [e["sequence"] for e in events.json()] == [1, 2, 3]
        client.post("/api/auth/logout").raise_for_status()
        assert client.get("/api/investigations").status_code == 401
        print(
            "PASS: authenticated API -> PostgreSQL -> Redis -> worker -> saved events "
            f"({investigation_id})"
        )


if __name__ == "__main__":
    main()
