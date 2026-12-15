"""Opt-in local Elasticsearch test. All provider responses are synthetic."""

import asyncio
import hashlib
import os
from pathlib import Path
from uuid import uuid4

import pytest

from graph_rag.config import IngestionOptions, QueryFilters, RetrievalOptions, Settings, SourceRule
from graph_rag.ingestion import pipeline
from graph_rag.ingestion.documents import discover_sources
from graph_rag.ingestion.extraction import Extraction
from graph_rag.retrieval.answering import retrieve
from graph_rag.retrieval.hybrid import fetch_chunks
from graph_rag.storage.cache import fingerprint, write_record
from graph_rag.storage.elasticsearch import create_elasticsearch_client
from graph_rag.storage.generations import CorpusError, resolve_snapshot

pytestmark = pytest.mark.skipif(
    os.environ.get("RAG_TEST_ELASTICSEARCH") != "1",
    reason="Set RAG_TEST_ELASTICSEARCH=1 for the local disposable Elasticsearch test",
)
PDF = Path(__file__).resolve().parents[2] / "data/examples/maintenance/site-safety-policy.pdf"
DOCX = Path(__file__).resolve().parents[2] / "data/examples/maintenance/ir042.docx"
BODY = "Incident IR-042 recommends MP-017. Pump P-101 inspection records are available."


class FakeEmbeddings:
    requests = 0

    def __init__(self, _settings):
        self.usage = {"requests": 0}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def get_text_embedding_batch(self, texts):
        type(self).requests += 1
        self.usage["requests"] += 1
        return [[1.0, 0.0, 0.0] for _ in texts]


class FakeDeepSeek:
    def __init__(self, settings):
        assert settings.deepseek_api_key
        self.usage = {"requests": 0}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def complete_json(self, _prompt, schema):
        assert schema is Extraction
        self.usage["requests"] += 1
        return schema.model_validate(
            {
                "assertions": [
                    {
                        "source": {"kind": "incident", "label": "IR-042"},
                        "target": {"kind": "procedure", "label": "MP-017"},
                        "relation": "RECOMMENDS_PROCEDURE",
                        "polarity": "affirmed",
                        "quote": "Incident IR-042 recommends MP-017.",
                    }
                ]
            }
        )


def prepare_fixture(root, path, settings):
    documents = []
    sources, _ = discover_sources(root, "lifecycle-test", settings.ingestion)
    for source in sources:
        digest = hashlib.sha256(source.path.read_bytes()).hexdigest()
        body = BODY if source.file_type == "docx" else "Obtain an inspection authorization."
        chunk_key = fingerprint([source.document_id, digest])
        chunk_path = f"{source.document_id}.json"
        record = {
            "document_id": source.document_id,
            "namespace": source.namespace,
            "relative_path": source.relative_path,
            "content_hash": digest,
            "file_type": source.file_type.value,
            "ingestion_mode": source.ingestion_mode.value,
            "document_type": source.document_type,
            "chunk_count": 1,
            "chunks_path": chunk_path,
        }
        write_record(
            path.parent / chunk_path,
            [
                {
                    "chunk_key": chunk_key,
                    "body_text": body,
                    "search_text": body,
                    "metadata": {
                        **{
                            key: record[key]
                            for key in (
                                "document_id",
                                "file_type",
                                "ingestion_mode",
                                "document_type",
                                "content_hash",
                            )
                        },
                        "source_namespace": source.namespace,
                        "source_path": source.relative_path,
                        "section": "Test section",
                        "heading_path": [],
                        "pages": [1] if source.file_type == "pdf" else [],
                        "source_item_refs": ["#/texts/1"],
                        "token_count": len(body),
                    },
                }
            ],
        )
        documents.append(record)
    write_record(
        path,
        {
            "status": "prepared",
            "namespace": "lifecycle-test",
            "documents": documents,
            "failures": [],
            "chunking": {},
            "skipped": [],
        },
    )


def test_failed_rebuild_and_mode_changes_preserve_generation_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "BailianEmbedding", FakeEmbeddings)
    monkeypatch.setattr(pipeline, "DeepSeekClient", FakeDeepSeek)
    prefix = "ragt" + uuid4().hex[:14]
    root = tmp_path / "sources"
    root.mkdir()
    pdf = root / "policy.pdf"
    pdf.write_bytes(PDF.read_bytes())
    prepared = tmp_path / "prepared" / "manifest.json"
    settings = Settings(
        _env_file=None,
        project_root=tmp_path,
        dashscope_api_key="fake",
        deepseek_api_key=None,
        deepseek_model=None,
        embedding_dimensions=3,
        elasticsearch_url="http://localhost:9200",
        elasticsearch_api_key=None,
        elasticsearch_username=None,
        elasticsearch_password=None,
    )

    async def run():
        async with create_elasticsearch_client(settings) as local:
            try:
                prepare_fixture(root, prepared, settings)
                basic = await pipeline.ingest_prepared(settings, prepared, root, prefix=prefix)
                assert basic["deepseek"]["requests"] == 0
                assert basic["counts"]["documents"] == 1
                old = await resolve_snapshot(local, prefix)
                renamed = root / "safety-renamed.pdf"
                pdf.rename(renamed)
                incident = root / "incident.docx"
                incident.write_bytes(DOCX.read_bytes())
                settings.deepseek_api_key = "fake"
                settings.deepseek_model = "deepseek-flash"
                settings.ingestion = IngestionOptions(
                    source_rules=(
                        SourceRule(
                            source_path="incident.docx",
                            document_type="incident_report",
                            ingestion_mode="graph_rag",
                        ),
                    ),
                )
                prepare_fixture(root, prepared, settings)
                mixed = await pipeline.ingest_prepared(settings, prepared, root, prefix=prefix)
                active = await resolve_snapshot(local, prefix)
                assert mixed["counts"] == {
                    "documents": 2,
                    "chunks": 2,
                    "entities": 2,
                    "relations": 1,
                }
                assert mixed["cache"]["vectors"]["hits"] == 1
                assert old != active
                options = RetrievalOptions(mode="combined", graph_hops=2, evidence_chunk_limit=4)
                result = await retrieve(local, active, "IR042 MP-017", [1.0, 0, 0], options)
                assert result.diagnostics["graph_paths"][0]["relation"] == "RECOMMENDS_PROCEDURE"
                assert len(result.diagnostics["graph_paths"]) == 1
                filtered = options.model_copy(update={"filters": QueryFilters(file_types=["pdf"])})
                result = await retrieve(local, active, "IR042 MP-017", [1.0, 0, 0], filtered)
                assert not result.diagnostics["graph_paths"]
                assert all(item.source == "safety-renamed.pdf" for item in result.evidence)
                old_result = await retrieve(local, old, "authorization", [1.0, 0, 0], options)
                assert {item.source for item in old_result.evidence} == {"policy.pdf"}
                assert (
                    await fetch_chunks(
                        local, active, [item.chunk_key for item in old_result.evidence], options
                    )
                    == {}
                )

                # Change the inventory after staging writes. Publication must leave active intact.
                original_validate = pipeline.validate_staging

                async def change_after_staging(*args):
                    await original_validate(*args)
                    renamed.unlink()

                with monkeypatch.context() as scoped:
                    scoped.setattr(pipeline, "validate_staging", change_after_staging)
                    with pytest.raises(CorpusError, match="inventory changed"):
                        await pipeline.ingest_prepared(settings, prepared, root, prefix=prefix)
                assert await resolve_snapshot(local, prefix) == active

                # Downgrade and replace the remaining source, then publish without DeepSeek.
                incident.write_bytes((DOCX.parent / "mp017-rev1.docx").read_bytes())
                settings.ingestion = IngestionOptions()
                settings.deepseek_api_key = None
                settings.deepseek_model = None
                prepare_fixture(root, prepared, settings)
                downgraded = await pipeline.ingest_prepared(settings, prepared, root, prefix=prefix)
                assert downgraded["counts"] == {
                    "documents": 1,
                    "chunks": 1,
                    "entities": 0,
                    "relations": 0,
                }
                assert downgraded["deepseek"]["requests"] == 0
                assert (await local.count(index=active.index("relations")))["count"] == 1
            finally:
                response = await local.indices.get(index=f"{prefix}_*", allow_no_indices=True)
                for name in response:
                    assert name.startswith(prefix + "_")
                    await local.indices.delete(index=name)

    asyncio.run(run())
