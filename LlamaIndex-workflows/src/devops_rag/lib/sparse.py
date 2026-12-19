import re
from collections import Counter
from hashlib import blake2b

SPARSE_ENCODER_VERSION = "lexical-tf-idf-v1"
type SparseBatch = tuple[list[list[int]], list[list[float]]]


def lexical_terms(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


def _term_id(term: str) -> int:
    return int.from_bytes(blake2b(term.encode(), digest_size=4).digest(), "big")


def _encode(texts: list[str], *, query: bool) -> SparseBatch:
    indices: list[list[int]] = []
    weights: list[list[float]] = []
    for text in texts:
        counts = Counter(_term_id(term) for term in lexical_terms(text))
        keys = sorted(counts)
        indices.append(keys)
        # Qdrant applies corpus IDF; term frequency is saturated with k1=1.2.
        weights.append(
            [1.0 if query else 2.2 * counts[key] / (1.2 + counts[key]) for key in keys]
        )
    return indices, weights


def encode_documents(texts: list[str]) -> SparseBatch:
    return _encode(texts, query=False)


def encode_queries(texts: list[str]) -> SparseBatch:
    return _encode(texts, query=True)
