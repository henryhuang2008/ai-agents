from pathlib import Path

from support_assistant.retrieval.index import LocalIndex, deterministic_embed, load_documents


root = Path(__file__).resolve().parents[1]
documents = load_documents(root / "data" / "knowledge")
index = LocalIndex(documents, deterministic_embed, "deterministic-local", 256)
index.save(root / "artifacts" / "index")
print(f"Built index with {len(index.chunks)} chunks.")
