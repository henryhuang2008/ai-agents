from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from workflows import Context
from workflows.errors import WorkflowRuntimeError

from devops_rag.config import Settings
from devops_rag.models.documents import IngestionReport
from devops_rag.repositories.source_repository import SourceRepository
from devops_rag.repositories.vector_repository import VectorRepository
from devops_rag.services.workflows.ingestion_events import (
    IngestionStartEvent,
    IngestionStopEvent,
)
from devops_rag.services.workflows.ingestion_workflow import (
    EmbeddingError as EmbeddingError,
)
from devops_rag.services.workflows.ingestion_workflow import IngestionWorkflow

if TYPE_CHECKING:
    from llama_index.core.base.embeddings.base import BaseEmbedding


class IngestionExecutionError(RuntimeError):
    pass


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        sources: SourceRepository,
        vectors: VectorRepository,
        embeddings: BaseEmbedding,
    ) -> None:
        self._workflow = IngestionWorkflow(settings, sources, vectors, embeddings)

    async def ingest(self, path: Path) -> IngestionReport:
        context = Context(self._workflow)
        try:
            result = await self._workflow.run(
                ctx=context, start_event=IngestionStartEvent(manifest_path=path)
            )
        except WorkflowRuntimeError as error:
            raise IngestionExecutionError(
                f"Ingestion workflow failed: {error}"
            ) from error
        if not isinstance(result, IngestionStopEvent):
            raise IngestionExecutionError(
                "Ingestion workflow returned an unexpected result."
            )
        return result.report
