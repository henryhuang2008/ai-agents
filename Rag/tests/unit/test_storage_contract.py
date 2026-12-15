"""Mapping and serialization checks do not need an Elasticsearch server."""

from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode
from llama_index.core.vector_stores.utils import metadata_dict_to_node, node_to_metadata_dict

from graph_rag.storage.elasticsearch import METADATA_KEYWORD_SUFFIX, chunk_index_definition


def test_explicit_vectors_keyword_filters_and_builtin_multilingual_fields():
    definition = chunk_index_definition(1024)
    fields = definition["mappings"]["properties"]
    assert fields["embedding"]["dims"] == 1024
    assert fields["embedding"]["similarity"] == "cosine"
    assert fields["content"]["analyzer"] == "standard"
    assert fields["content"]["fields"]["cjk"]["analyzer"] == "cjk"
    assert fields["metadata"]["properties"]["ingestion_mode"]["type"] == "keyword"
    assert METADATA_KEYWORD_SUFFIX == ""


def test_node_metadata_round_trip_preserves_source_and_pages():
    node = TextNode(
        id_="chunk-id",
        text="Source body",
        metadata={"pages": [1, 2], "ingestion_mode": "rag_only"},
        relationships={NodeRelationship.SOURCE: RelatedNodeInfo(node_id="document-id")},
    )
    metadata = node_to_metadata_dict(node, remove_text=True)
    restored = metadata_dict_to_node(metadata, text=node.text)
    assert metadata["document_id"] == "document-id"
    assert restored.node_id == "chunk-id"
    assert restored.metadata["pages"] == [1, 2]
    assert restored.text == "Source body"
