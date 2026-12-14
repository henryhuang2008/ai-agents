import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlparse

from langchain_core.runnables import RunnableConfig
from langchain_core.tracers.langchain import LangChainTracer
from langchain_core.tracers.schemas import Run
from langsmith import Client, tracing_context
from urllib3.util.retry import Retry

from app.core.config import Settings

logger = logging.getLogger(__name__)


def sanitize_run(run: Run) -> None:
    """Token events, exception text and serialized closures can contain payloads too."""
    allowed = {
        "investigation_id",
        "request_id",
        "provider",
        "model",
        "environment",
        "langgraph_step",
        "langgraph_node",
        "langgraph_checkpoint_ns",
        "ls_provider",
        "ls_model_name",
        "ls_model_type",
    }
    metadata = run.extra.get("metadata", {})
    safe = {
        key: value
        for key, value in metadata.items()
        if key in allowed and isinstance(value, (str, int, bool))
    }
    flags = {
        key: run.extra[key]
        for key in ("__disabled", "defers_inputs", "inputs_is_truthy")
        if isinstance(run.extra.get(key), bool)
    }
    run.extra = {**flags, "metadata": safe}
    run.inputs, run.outputs, run.events = {}, {}, []
    run.serialized = {"name": run.name}
    if run.error:
        run.error = "Execution failed. Review sanitized application diagnostics."


class SanitizedTracer(LangChainTracer):
    def _persist_run_single(self, run: Run) -> None:
        sanitize_run(run)
        super()._persist_run_single(run)

    @staticmethod
    def _update_run_single(run: Run) -> None:
        sanitize_run(run)
        LangChainTracer._update_run_single(run)


def trace_configuration_error(settings: Settings) -> str | None:
    if not settings.langsmith_api_key.get_secret_value().strip():
        return "LANGSMITH_API_KEY is required for tracing."
    endpoint = urlparse(settings.langsmith_endpoint)
    if (
        endpoint.scheme != "https"
        or not endpoint.hostname
        or endpoint.username
        or endpoint.password
        or endpoint.query
        or endpoint.fragment
    ):
        return (
            "LANGSMITH_ENDPOINT must be an HTTPS endpoint without credentials or query parameters."
        )
    if settings.langsmith_workspace_id.strip():
        try:
            uuid.UUID(settings.langsmith_workspace_id.strip())
        except ValueError:
            return "LANGSMITH_WORKSPACE_ID must be a workspace UUID, not a name or URL."
    return None


@contextmanager
def trace_run(
    settings: Settings, run_id: uuid.UUID, metadata: dict[str, str], *, client_factory: Any = Client
) -> Iterator[RunnableConfig]:
    client: Any = None
    callbacks: list[Any] = []
    trace_id = uuid.uuid4()
    if settings.langsmith_tracing:
        if issue := trace_configuration_error(settings):
            logger.warning("tracing_disabled reason=%s", issue)
        else:
            try:
                client = client_factory(
                    api_url=settings.langsmith_endpoint,
                    api_key=settings.langsmith_api_key.get_secret_value(),
                    workspace_id=settings.langsmith_workspace_id.strip() or None,
                    auto_batch_tracing=True,
                    hide_inputs=True,
                    hide_outputs=True,
                    omit_traced_runtime_info=True,
                    timeout_ms=5000,
                    retry_config=Retry(total=0),
                    tracing_error_callback=lambda exc: logger.warning(
                        "trace_export_failed error_type=%s", type(exc).__name__
                    ),
                )
                callbacks = [
                    SanitizedTracer(client=client, project_name=settings.langsmith_project)
                ]
            except Exception as exc:
                logger.warning("tracing_disabled error_type=%s", type(exc).__name__)
                client = None
    # LangChain suppresses explicit tracers when the context is disabled. When enabled,
    # it detects the supplied tracer and reuses it rather than adding a duplicate.
    with tracing_context(
        enabled=bool(callbacks), client=client, project_name=settings.langsmith_project
    ):
        try:
            yield {
                "callbacks": callbacks,
                "metadata": {**metadata, "investigation_id": str(run_id)},
                "run_id": trace_id,
                "run_name": "incident-investigation",
            }
        finally:
            if client:
                for operation in (client.flush, client.close):
                    try:
                        operation(timeout=2)
                    except Exception as exc:
                        logger.warning("trace_flush_failed error_type=%s", type(exc).__name__)
