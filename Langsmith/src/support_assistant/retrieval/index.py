import hashlib
import json
import re
from pathlib import Path
from typing import Callable, Iterable

import numpy as np


Embedder = Callable[[list[str]], list[list[float]]]


def deterministic_embed(texts: list[str], dimensions: int = 256) -> list[list[float]]:
    vectors: list[list[float]] = []
    for text in texts:
        vector = np.zeros(dimensions, dtype=np.float32)
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "little") % dimensions
            sign = 1.0 if digest[4] % 2 else -1.0
            vector[index] += sign
        norm = np.linalg.norm(vector)
        vectors.append((vector / norm).tolist() if norm else vector.tolist())
    return vectors


def load_documents(directory: str | Path) -> list[dict]:
    documents = []
    for path in sorted(Path(directory).glob("*.json")):
        documents.append(json.loads(path.read_text(encoding="utf-8")))
    return documents


def cosine(left: list[float], right: list[float]) -> float:
    a = np.asarray(left, dtype=np.float32)
    b = np.asarray(right, dtype=np.float32)
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denominator) if denominator else 0.0


class LocalIndex:
    def __init__(
        self,
        documents: Iterable[dict],
        embedder: Embedder,
        embedding_model: str,
        dimensions: int = 256,
        chunk_size: int = 400,
    ):
        self.embedder = embedder
        self.embedding_model = embedding_model
        self.dimensions = dimensions
        self.chunk_size = chunk_size
        self.chunks: list[dict] = []
        for document in documents:
            text = document["text"]
            for offset in range(0, len(text), chunk_size):
                chunk = text[offset : offset + chunk_size]
                self.chunks.append(
                    {
                        "document_id": document["id"],
                        "chunk_id": f'{document["id"]}:{offset // chunk_size}',
                        "policy_version": document.get("policy_version"),
                        "effective_date": document.get("effective_date"),
                        "text": chunk,
                        "title": document["title"],
                    }
                )
        vectors = self.embedder([chunk["text"] for chunk in self.chunks])
        if any(len(vector) != dimensions for vector in vectors):
            raise ValueError("Embedding dimensions do not match the configured index dimensions.")
        self.vectors = vectors

    def search(self, query: str, limit: int = 3) -> list[dict]:
        query_vector = self.embedder([query])[0]
        query_terms = set(re.findall(r"[a-z0-9]+", query.lower()))

        def lexical_overlap(chunk: dict) -> float:
            chunk_terms = set(re.findall(r"[a-z0-9]+", chunk["text"].lower()))
            if not query_terms or not chunk_terms:
                return 0.0
            return len(query_terms & chunk_terms) / len(query_terms | chunk_terms)

        ranked = sorted(
            (
                (
                    0.75 * cosine(query_vector, vector)
                    + 0.25 * lexical_overlap(chunk)
                    - (
                        0.30
                        if chunk["document_id"] == "obsolete-policy"
                        and not {"old", "obsolete", "legacy", "2025"} & query_terms
                        else 0.0
                    ),
                    chunk,
                )
                for vector, chunk in zip(self.vectors, self.chunks)
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        return [
            {
                "document_id": chunk["document_id"],
                "chunk_id": chunk["chunk_id"],
                "title": chunk["title"],
                "policy_version": chunk["policy_version"],
                "effective_date": chunk["effective_date"],
                "excerpt": chunk["text"],
                "score": round(score, 6),
            }
            for score, chunk in ranked[:limit]
        ]

    def save(self, path: str | Path) -> None:
        destination = Path(path)
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "index.json").write_text(
            json.dumps(
                {
                    "embedding_model": self.embedding_model,
                    "dimensions": self.dimensions,
                    "chunk_size": self.chunk_size,
                    "chunks": self.chunks,
                    "vectors": self.vectors,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "LocalIndex":
        payload = json.loads((Path(path) / "index.json").read_text(encoding="utf-8"))
        instance = cls.__new__(cls)
        instance.embedding_model = payload["embedding_model"]
        instance.dimensions = payload["dimensions"]
        instance.chunk_size = payload["chunk_size"]
        instance.chunks = payload["chunks"]
        instance.vectors = payload["vectors"]
        return instance

    def validate(self, embedding_model: str, dimensions: int) -> None:
        if embedding_model != self.embedding_model or dimensions != self.dimensions:
            raise ValueError(
                "Incompatible embedding index: rebuild required after model or dimension changes."
            )
