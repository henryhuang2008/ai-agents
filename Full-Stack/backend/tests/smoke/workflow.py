"""Read back a saved live run after restart; no model or tracing API calls."""

import argparse
import json
from typing import Any

import httpx

from app.core.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("investigation_id")
    args = parser.parse_args()
    settings = get_settings()
    with httpx.Client(
        base_url="http://127.0.0.1:8000", timeout=10, headers={"Origin": settings.frontend_origin}
    ) as client:
        login = client.post(
            "/api/auth/login",
            json={
                "email": settings.demo_email,
                "password": settings.demo_password.get_secret_value(),
            },
        )
        login.raise_for_status()
        client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        base = f"/api/investigations/{args.investigation_id}"

        def get(path: str) -> Any:
            response = client.get(base + path)
            response.raise_for_status()
            return response.json()

        record, controls, messages = get(""), get("/controls"), get("/messages")
        events: list[dict[str, Any]] = []
        while True:
            batch = get(f"/events?after={events[-1]['sequence'] if events else 0}")
            events.extend(batch)
            if len(batch) < 100:
                break
        assert record["report"] and record["status"] == "awaiting_approval"
        assert controls["approvals"][-1]["status"] == "pending" and not controls["actions"]
        assert any(
            message["role"] == "assistant" and message["status"] == "complete"
            for message in messages
        )
        assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
        deltas = [event for event in events if event["type"] == "message.delta"]
        assert deltas, "The public provider draft was not persisted"
        cursor = events[-2]["sequence"]
        with client.stream("GET", base + f"/stream?after={cursor}") as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line.startswith("data: "):
                    replay = json.loads(line[6:])
                    assert replay["sequence"] == cursor + 1
                    break
        client.post("/api/auth/logout").raise_for_status()
        print(
            json.dumps(
                {
                    "status": "passed",
                    "approval_survived_restart": True,
                    "persisted_draft_chunks": len(deltas),
                    "sse_replay": True,
                    "investigation_id": record["id"],
                    "model_api_calls": 0,
                }
            )
        )


if __name__ == "__main__":
    main()
