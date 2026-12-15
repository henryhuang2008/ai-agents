"""Run a full corpus rebuild as an ordinary Python script."""

import asyncio
import json
import os
from pathlib import Path

from elasticsearch import ApiError, TransportError
from elasticsearch.helpers import BulkIndexError

from graph_rag.config import ConfigurationError, Settings
from graph_rag.llm.transport import ProviderError
from graph_rag.storage.generations import CorpusError
from prepare_documents import MAINTENANCE_OPTIONS

USE_MAINTENANCE_EXAMPLE = True
# Optional explicit manifest to reuse. Source files and routing must still match.
PREPARED_MANIFEST: Path | None = None
PDF_MODEL_ARTIFACTS: Path | None = None
INDEX_PREFIX = "rag"


def main() -> None:
    try:
        settings = Settings()
        os.environ.setdefault("HF_HOME", str(settings.project_root / ".cache/huggingface"))

        from graph_rag.ingestion.pipeline import ingest_prepared
        from graph_rag.ingestion.preparation import prepare_documents

        source_root = settings.resolve_path(settings.documents_dir)
        namespace = "documents"
        if USE_MAINTENANCE_EXAMPLE:
            source_root = settings.project_root / "data/examples/maintenance"
            namespace = "maintenance-synthetic"
            settings.ingestion = MAINTENANCE_OPTIONS.model_copy(
                update={"chunk_target_tokens": settings.ingestion.chunk_target_tokens}
            )

        manifest_path = PREPARED_MANIFEST
        if manifest_path is None:
            output, manifest = prepare_documents(
                settings,
                source_root=source_root,
                namespace=namespace,
                artifacts_path=PDF_MODEL_ARTIFACTS,
            )
            manifest_path = output / "manifest.json"
            if manifest["status"] != "prepared":
                raise CorpusError(f"Preparation failed. See {manifest_path}")
        result = asyncio.run(
            ingest_prepared(settings, manifest_path, source_root, prefix=INDEX_PREFIX)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ConfigurationError, CorpusError, ProviderError, OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    except (ApiError, TransportError, BulkIndexError) as exc:
        raise SystemExit(f"Elasticsearch ingestion failed ({type(exc).__name__}).") from None


if __name__ == "__main__":
    main()
