from pathlib import Path

from devops_rag.lib.sparse import encode_documents, encode_queries


def test_lexical_encoding_reuses_exact_document_terms() -> None:
    path = Path(__file__).resolve().parents[1] / "fixtures" / "memory-limits.md"
    text = path.read_text(encoding="utf-8")
    indices, weights = encode_documents([text])
    query_indices, query_weights = encode_queries(["OOM"])
    assert encode_documents([text]) == (indices, weights)
    assert set(query_indices[0]).issubset(indices[0])
    assert query_weights == [[1.0]]
    assert len(indices[0]) == len(set(indices[0])) == len(weights[0])
