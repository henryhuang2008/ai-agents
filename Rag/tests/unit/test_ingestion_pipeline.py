"""Ingestion record and publication regression tests without external services."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from graph_rag.config import Settings
from graph_rag.ingestion import pipeline
from graph_rag.storage.cache import ResultCache
from graph_rag.storage.generations import CONTROL_ID, CorpusError, Snapshot


@pytest.mark.parametrize("include_graph", [False, True])
def test_standard_and_graph_steps_route_chunks_separately(tmp_path, monkeypatch, include_graph):
    settings = Settings(_env_file=None, project_root=tmp_path)
    chunks = [{"metadata": {"ingestion_mode": "rag_only"}}]
    modes = ["rag_only"]
    if include_graph:
        chunks.append({"metadata": {"ingestion_mode": "graph_rag"}})
        modes.append("graph_rag")
    cache = ResultCache(tmp_path, "test")
    calls = []

    class Provider:
        def __init__(self, _settings):
            self.usage = {"requests": 1}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    class GraphProvider(Provider):
        def __init__(self, settings):
            super().__init__(settings)
            calls.append(("graph_client", None))

    def embed(_provider, _cache, _identity, received_chunks, _batch_size):
        calls.append(("standard", list(received_chunks)))
        return {"vectors": [1.0]}

    def extract(_provider, _cache, _contract, received_chunks, _context):
        calls.append(("graph", list(received_chunks)))
        return {"entity": {}}, {"relation": {}}

    monkeypatch.setattr(pipeline, "BailianEmbedding", Provider)
    monkeypatch.setattr(pipeline, "DeepSeekClient", GraphProvider)
    monkeypatch.setattr(pipeline, "document_vectors", embed)
    monkeypatch.setattr(pipeline, "extract_graph", extract)

    _, vectors, standard_usage = pipeline.prepare_standard_rag(settings, chunks, cache)
    _, entities, relations, graph_usage = pipeline.prepare_graph_rag(settings, chunks, modes, cache)

    assert vectors == {"vectors": [1.0]}
    assert standard_usage == {"requests": 1}
    assert calls[0] == ("standard", chunks)
    if include_graph:
        assert calls[1:] == [("graph_client", None), ("graph", [chunks[1]])]
        assert (entities, relations, graph_usage) == (
            {"entity": {}},
            {"relation": {}},
            {"requests": 1},
        )
    else:
        assert len(calls) == 1
        assert (entities, relations, graph_usage) == (
            {},
            {},
            {"requests": 0, "status": "not_requested"},
        )


def test_document_records_preserve_graph_status_and_evidence_metadata(tmp_path):
    records = []
    chunks = []
    for doc_id, mode in (("linked", "graph_rag"), ("empty", "graph_rag"), ("plain", "rag_only")):
        path = tmp_path / f"{doc_id}.txt"
        path.write_text("source", encoding="utf-8")
        records.append(
            {
                "document_id": doc_id,
                "relative_path": path.name,
                "document_type": "manual",
                "ingestion_mode": mode,
            }
        )
        chunks.append(
            {
                "chunk_key": doc_id,
                "body_text": "Pump P-101 needs inspection.",
                "metadata": {
                    "document_id": doc_id,
                    "ingestion_mode": mode,
                    "heading_path": ["Revision 2"],
                },
            }
        )
    entities = {
        "pump": {"evidence_chunks": ["linked"]},
        "inspection": {"evidence_chunks": ["linked"]},
    }
    relations = {
        "edge": {
            "chunk_key": "linked",
            "document_id": "linked",
            "source_id": "pump",
            "target_id": "inspection",
            "quote": "Pump P-101 needs inspection.",
        }
    }
    manifest = {"documents": records, "chunking": {}, "namespace": "test"}
    identity, contract = {"model": "embedding"}, {"model": "graph"}

    documents, counts = pipeline.build_document_records(
        manifest, chunks, entities, relations, tmp_path, identity, contract
    )

    assert [documents[key]["graph_status"] for key in ("linked", "empty", "plain")] == [
        "completed",
        "completed_empty",
        "not_requested",
    ]
    assert documents["linked"]["graph_extraction"] == contract
    assert documents["plain"]["graph_extraction"] is None
    assert chunks[0]["metadata"]["entity_ids"] == ["inspection", "pump"]
    assert relations["edge"]["equipment_ids"] == records[0]["equipment_ids"]
    assert records[0]["revision"] == "2"
    assert counts == {"documents": 4, "chunks": 3, "entities": 2, "relations": 1}
    assert documents[CONTROL_ID]["counts"] == counts


@pytest.mark.parametrize("published", [True, False])
def test_publication_reports_outcome_after_validation(tmp_path, monkeypatch, published):
    settings = Settings(_env_file=None, project_root=tmp_path)
    manifest = {"documents": [{"ingestion_mode": "rag_only"}]}
    counts = {"documents": 2, "chunks": 1, "entities": 0, "relations": 0}
    snapshot = Snapshot("rag", "new")
    client = SimpleNamespace(close=AsyncMock())
    events = []

    class Embedder:
        def __init__(self, _settings):
            self.usage = {"requests": 1}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def verify(*_args):
        events.append("verify")

    async def validate(*_args):
        events.append("validate")

    async def publish(*_args):
        events.append("publish")
        if not published:
            raise RuntimeError("publication failed")

    monkeypatch.setattr(pipeline, "load_prepared", lambda _: (manifest, []))
    monkeypatch.setattr(pipeline, "verify_source_inventory", verify)
    monkeypatch.setattr(Settings, "validate_for_ingestion", lambda *_args: None)
    monkeypatch.setattr(pipeline.Snapshot, "new", lambda _: snapshot)
    monkeypatch.setattr(pipeline, "create_elasticsearch_client", lambda _: client)
    monkeypatch.setattr(pipeline, "resolve_snapshot", AsyncMock(return_value=None))
    monkeypatch.setattr(pipeline, "BailianEmbedding", Embedder)
    monkeypatch.setattr(pipeline, "document_vectors", lambda *_args: {})
    monkeypatch.setattr(
        pipeline, "build_document_records", lambda *_args: ({"doc": {}, CONTROL_ID: {}}, counts)
    )
    monkeypatch.setattr(pipeline, "create_staging", AsyncMock())
    monkeypatch.setattr(pipeline, "index_records", AsyncMock())
    monkeypatch.setattr(pipeline, "index_chunks", AsyncMock())
    monkeypatch.setattr(pipeline, "validate_staging", validate)
    monkeypatch.setattr(pipeline, "publish", publish)

    async def run():
        if published:
            report = await pipeline.ingest_prepared(settings, tmp_path / "manifest.json", tmp_path)
            assert report["counts"]["documents"] == 1
            assert report["deepseek"] == {"requests": 0, "status": "not_requested"}
        else:
            with pytest.raises(RuntimeError, match="publication failed"):
                await pipeline.ingest_prepared(settings, tmp_path / "manifest.json", tmp_path)

    asyncio.run(run())
    assert events == ["verify", "validate", "verify", "publish"]
    client.close.assert_awaited_once()
    report_path = next(settings.resolve_path(settings.state_dir).glob("ingest-*.json"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == ("published" if published else "publication_unconfirmed")
    if not published:
        assert report["error_type"] == "RuntimeError"


def test_graph_failure_aborts_mixed_generation(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, project_root=tmp_path)
    modes = ["rag_only", "graph_rag"]
    manifest = {"documents": [{"ingestion_mode": mode} for mode in modes]}
    chunks = [{"metadata": {"ingestion_mode": mode}} for mode in modes]
    client = SimpleNamespace(close=AsyncMock())
    create_staging = AsyncMock()

    class FailingGraphProvider:
        def __init__(self, _settings):
            pass

        def __enter__(self):
            raise RuntimeError("graph unavailable")

        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(pipeline, "load_prepared", lambda _: (manifest, chunks))
    monkeypatch.setattr(pipeline, "verify_source_inventory", lambda *_args: None)
    monkeypatch.setattr(Settings, "validate_for_ingestion", lambda *_args: None)
    monkeypatch.setattr(pipeline, "create_elasticsearch_client", lambda _: client)
    monkeypatch.setattr(pipeline, "resolve_snapshot", AsyncMock(return_value=None))
    monkeypatch.setattr(pipeline, "prepare_standard_rag", lambda *_args: ({}, {}, {"requests": 1}))
    monkeypatch.setattr(pipeline, "DeepSeekClient", FailingGraphProvider)
    monkeypatch.setattr(pipeline, "create_staging", create_staging)

    with pytest.raises(RuntimeError, match="graph unavailable"):
        asyncio.run(pipeline.ingest_prepared(settings, tmp_path / "manifest.json", tmp_path))
    create_staging.assert_not_awaited()
    client.close.assert_awaited_once()
    report_path = next(settings.resolve_path(settings.state_dir).glob("ingest-*.json"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "failed"
    assert report["error_type"] == "RuntimeError"


def test_index_chunks_rejects_changed_or_duplicate_ids(monkeypatch):
    store = SimpleNamespace(async_add=AsyncMock(return_value=["one", "one"]))
    monkeypatch.setattr(pipeline, "to_node", lambda _: SimpleNamespace(embedding=None))
    monkeypatch.setattr(pipeline, "create_chunk_store", lambda *_args: store)
    chunks = [
        {"chunk_key": "one", "metadata": {}},
        {"chunk_key": "two", "metadata": {}},
    ]
    with pytest.raises(CorpusError, match="did not preserve"):
        asyncio.run(
            pipeline.index_chunks(None, Snapshot("rag", "new"), chunks, {"one": [1], "two": [2]})
        )
