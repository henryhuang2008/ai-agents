"""Opt-in write verification; works with LangSmith keys lacking trace read access."""

import json
from typing import Any

import requests
from langsmith import Client

from app.core.config import Settings


class TraceVerifier:
    def __init__(self, settings: Settings) -> None:
        self.posted: list[dict[str, Any]] = []
        verifier = self

        class VerifiedSession(requests.Session):
            def send(self, request: Any, **kwargs: Any) -> Any:
                payload: dict[str, Any] | None = None
                if request.method in {"POST", "PATCH"} and "/runs" in request.url:
                    payload = json.loads(request.body)
                    if payload.get("inputs") or payload.get("outputs"):
                        raise RuntimeError("Trace payload redaction failed; export prevented")
                    if payload.get("events"):
                        raise RuntimeError("Stream token events detected; export prevented")
                    secrets = (
                        settings.langsmith_api_key.get_secret_value(),
                        settings.deepseek_api_key.get_secret_value(),
                        settings.app_secret_key.get_secret_value(),
                        settings.database_url.get_secret_value(),
                    )
                    if any(secret and secret in str(request.body) for secret in secrets):
                        raise RuntimeError("Credential detected in trace payload; export prevented")
                response = super().send(request, **kwargs)
                if payload is not None and request.method == "POST" and response.ok:
                    verifier.posted.append(payload)
                return response

        self.session = VerifiedSession()

    def client_factory(self, **kwargs: Any) -> Client:
        # Individual accepted writes make the opt-in probe observable without GET permissions.
        # Normal application tracing continues to use the SDK's batched exporter.
        kwargs["auto_batch_tracing"] = False
        kwargs["session"] = self.session
        return Client(**kwargs)

    def verify(self) -> dict[str, Any]:
        kinds = {payload.get("run_type") for payload in self.posted}
        if not {"chain", "tool", "llm"}.issubset(kinds):
            raise RuntimeError("LangSmith did not accept all expected trace spans")
        roots = [payload for payload in self.posted if not payload.get("parent_run_id")]
        if len(roots) != 1 or not all(
            str(payload.get("trace_id")) == str(roots[0]["id"]) for payload in self.posted
        ):
            raise RuntimeError("Trace spans did not share one root")
        return {
            "trace_status": "passed",
            "span_types": sorted(kinds),
            "payloads_redacted": True,
            "trace_id": str(roots[0]["id"]),
        }
