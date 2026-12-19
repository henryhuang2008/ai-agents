from pathlib import Path

import pytest

from devops_rag.config import Settings
from devops_rag.lib.reranking import create_reranker, rerank_documents


@pytest.mark.live
async def test_real_bailian_reranker_prioritizes_matching_runbook() -> None:
    runbooks = Path(__file__).resolve().parents[2] / "data" / "runbooks"
    docs = [
        (runbooks / name).read_text(encoding="utf-8")
        for name in ("service-connectivity.md", "oomkilled.md")
    ]
    hits = await rerank_documents(
        create_reranker(Settings()),
        "Why are Kubernetes pods OOMKilled after deployment?",
        docs,
        2,
    )
    assert [hit.index for hit in hits] == [1, 0]
    assert hits[0].relevance_score > hits[1].relevance_score
