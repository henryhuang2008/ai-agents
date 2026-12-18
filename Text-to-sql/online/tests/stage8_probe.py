"""Cross-project Stage 8 verification through the online artifact interface."""

import json
import os
from pathlib import Path

from llama_index.core.embeddings import MockEmbedding

from execution.runner import execute_proposal
from generation.contract import SQLProposal
from grounding.artifacts import read_published_catalog
from grounding.retrieval import ground_question
from settings import OnlineSettings
from validation.policy import QueryDenied


def main():
    catalog_dir = Path(os.environ["STAGE8_CATALOG_DIR"])
    context_path = Path(os.environ["STAGE8_CONTEXT_PATH"])
    report = os.environ["STAGE8_TARGET_REPORT"]
    directory = os.environ["STAGE8_DIRECTORY_REPORT"]
    expected = os.environ["STAGE8_EXPECTED"]
    settings = OnlineSettings.from_environment("delivery")
    proposal = SQLProposal(status="proposal", sql=f"SELECT seller_id, late_delivery_target FROM {report} ORDER BY seller_id",
                           parameters=[], referenced_objects=[report], assumptions=[])

    if expected == "denied":
        grounded = json.loads(context_path.read_text(encoding="utf-8"))
        try:
            execute_proposal(proposal, settings, catalog_dir, grounded)
        except QueryDenied:
            print("Stale proposal denied after live schema or permission change.")
            return 0
        raise AssertionError("A stale proposal was executed")

    published = read_published_catalog(catalog_dir)
    result = ground_question("Show seller targets and late delivery target rates", settings, catalog_dir,
                             embedding=MockEmbedding(embed_dim=settings.embedding_dimensions))
    assert result["status"] == "ready" and report in result["context"]["objects"], result["status"]
    assert len(execute_proposal(proposal, settings, catalog_dir, result["context"])["rows"]) == 2
    context_path.write_text(json.dumps(result["context"]), encoding="utf-8")

    context = {**published.catalog["profiles"]["delivery"], "catalog_version": published.version}
    joined = SQLProposal(status="proposal", sql=f"SELECT t.seller_id, d.seller_label, t.late_delivery_target FROM {report} t "
                         f"JOIN {directory} d ON t.seller_id = d.seller_id ORDER BY t.seller_id", parameters=[],
                         referenced_objects=[report, directory], assumptions=[])
    assert execute_proposal(joined, settings, catalog_dir, context)["rows"] == [
        ["synthetic-seller-a", "Seller A", "0.0250"], ["synthetic-seller-b", "Seller B", "0.0500"],
    ]
    print("Synthetic target retrieval and approved join executed correctly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
