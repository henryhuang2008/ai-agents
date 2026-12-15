"""Run Stage 3 document preparation from the IDE using the settings below."""

import os
from pathlib import Path

from graph_rag.config import IngestionOptions, Settings, SourceRule

USE_MAINTENANCE_EXAMPLE = True
# Optional path to local Docling PDF model artifacts.
PDF_MODEL_ARTIFACTS: Path | None = None

MAINTENANCE_OPTIONS = IngestionOptions(
    category_modes={
        "manual": "graph_rag",
        "procedure": "graph_rag",
        "incident_report": "graph_rag",
    },
    source_rules=(
        SourceRule(source_path="site-safety-policy.pdf", document_type="policy"),
        SourceRule(source_path="p101-manual.pdf", document_type="manual"),
        SourceRule(source_path="p102-manual.pdf", document_type="manual"),
        SourceRule(source_path="mp017-rev1.docx", document_type="procedure"),
        SourceRule(source_path="mp017-rev2.docx", document_type="procedure"),
        SourceRule(source_path="ir042.docx", document_type="incident_report"),
    ),
)


def main() -> None:
    settings = Settings()
    os.environ.setdefault("HF_HOME", str(settings.project_root / ".cache/huggingface"))

    from graph_rag.ingestion.preparation import prepare_documents

    source_root = settings.resolve_path(settings.documents_dir)
    namespace = "documents"
    if USE_MAINTENANCE_EXAMPLE:
        source_root = settings.project_root / "data/examples/maintenance"
        namespace = "maintenance-synthetic"
        # Keep the configured chunk target and use the fixture routing rules.
        settings.ingestion = settings.ingestion.model_copy(
            update={
                "default_mode": MAINTENANCE_OPTIONS.default_mode,
                "category_modes": MAINTENANCE_OPTIONS.category_modes,
                "source_rules": MAINTENANCE_OPTIONS.source_rules,
            }
        )
    output, manifest = prepare_documents(
        settings, source_root=source_root, namespace=namespace, artifacts_path=PDF_MODEL_ARTIFACTS
    )
    for item in [*manifest["skipped"], *manifest["failures"]]:
        print(f"{item.get('relative_path', 'Input')}: {item['reason']}")
    print(f"Prepared {len(manifest['documents'])} documents. Manifest: {output / 'manifest.json'}")
    if manifest["status"] != "prepared":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
