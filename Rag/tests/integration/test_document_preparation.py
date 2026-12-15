"""Exercise real Docling DOCX conversion without hosted services or model downloads."""

import json
from pathlib import Path
from shutil import copyfile

import pytest

pytest.importorskip("docling")

from llama_index.core.schema import MetadataMode

from graph_rag.config import IngestionOptions, Settings, SourceRule
from graph_rag.ingestion.chunking import DocumentChunker, to_node
from graph_rag.ingestion.documents import SourceConverter, SourceError, discover_sources
from graph_rag.ingestion.preparation import prepare_documents

FIXTURES = Path(__file__).resolve().parents[2] / "data/examples/maintenance"


def test_document_preparation_preserves_table_citations_and_node_identity(tmp_path):
    input_dir = tmp_path / "inputs"
    input_dir.mkdir()
    copyfile(FIXTURES / "mp017-rev2.docx", input_dir / "procedure.docx")
    (input_dir / "readme.txt").write_text("unsupported", encoding="utf-8")
    options = IngestionOptions(
        category_modes={"procedure": "graph_rag"},
        source_rules=(SourceRule(source_path="procedure.docx", document_type="procedure"),),
    )
    settings = Settings(_env_file=None, project_root=tmp_path, ingestion=options)
    output, manifest = prepare_documents(settings, source_root=input_dir, namespace="test")
    assert manifest["status"] == "prepared"
    assert manifest["skipped"][0]["relative_path"] == "readme.txt"
    record = manifest["documents"][0]
    assert record["ingestion_mode"] == "graph_rag"
    assert record["file_type"] == "docx"
    assert (output / record["docling_path"]).is_file()
    chunks = json.loads((output / record["chunks_path"]).read_text(encoding="utf-8"))
    register_chunks = [chunk for chunk in chunks if "CK-" in chunk["body_text"]]
    assert len(register_chunks) >= 2
    assert all("Evidence field" in chunk["body_text"] for chunk in register_chunks)
    assert all(
        chunk["metadata"]["section"].endswith("Inspection register") for chunk in register_chunks
    )
    assert all(not chunk["metadata"]["pages"] for chunk in chunks)
    assert any(
        "CK-14" in chunk["body_text"] and "Record location" in chunk["body_text"]
        for chunk in register_chunks
    )
    sample = register_chunks[0]
    assert sample["body_text"] != sample["search_text"]
    node = to_node(sample)
    assert node.get_content(MetadataMode.EMBED) == sample["search_text"]
    assert node.ref_doc_id == record["document_id"]
    assert node.metadata["source_item_refs"]

    sources, _ = discover_sources(input_dir, "test", options)
    converted = SourceConverter().convert(sources[0])
    replay = list(
        DocumentChunker(options.chunk_target_tokens, settings.embedding_max_request_bytes).chunks(
            converted
        )
    )
    assert [chunk["chunk_key"] for chunk in replay] == [chunk["chunk_key"] for chunk in chunks]


def test_corrupt_required_source_is_reported_without_prepared_status(tmp_path):
    input_dir = tmp_path / "inputs"
    input_dir.mkdir()
    (input_dir / "invalid.docx").write_bytes(b"invalid DOCX")
    settings = Settings(_env_file=None, project_root=tmp_path)
    output, manifest = prepare_documents(settings, source_root=input_dir, namespace="test")
    assert manifest["status"] == "failed"
    assert manifest["failures"][0]["relative_path"] == "invalid.docx"
    assert (output / "manifest.json").is_file()
    assert not manifest["documents"]


def test_output_cannot_be_rediscovered_as_input(tmp_path):
    settings = Settings(_env_file=None, project_root=tmp_path, processed_dir=tmp_path / "out")
    with pytest.raises(SourceError, match="outside the source directory"):
        prepare_documents(settings, source_root=tmp_path, namespace="test")
