from hashlib import sha256
from pathlib import Path

from devops_rag.utils.hashing import sha256_text


def test_sha256_of_real_document() -> None:
    path = Path(__file__).resolve().parents[1] / "fixtures" / "memory-limits.md"
    content = path.read_text(encoding="utf-8")
    assert sha256_text(content) == sha256(content.encode()).hexdigest()
