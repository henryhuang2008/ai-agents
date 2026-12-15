"""Regression checks for evidence, scoping, citation and fusion contracts."""

import pytest

from graph_rag.config import QueryFilters, RetrievalOptions
from graph_rag.ingestion.extraction import Endpoint, entity_record, validated_assertions
from graph_rag.llm.transport import ProviderResponseError
from graph_rag.retrieval.answering import CitedAnswer, Claim, Evidence, validate_answer
from graph_rag.retrieval.hybrid import reciprocal_rank_fusion, scope_filters


def assertion():
    return {
        "source": {"kind": "incident", "label": "IR-042"},
        "target": {"kind": "procedure", "label": "MP-017"},
        "relation": "RECOMMENDS_PROCEDURE",
        "polarity": "affirmed",
        "quote": "IR-042 recommends MP-017 to review the finding.",
    }


def test_graph_requires_exact_quote_and_correct_endpoint_types():
    entry = assertion()
    assert validated_assertions({"assertions": [entry]}, entry["quote"]).assertions
    with pytest.raises(ValueError, match="absent"):
        validated_assertions(
            {"assertions": [entry]}, entry["quote"].replace("recommends", "rejects")
        )
    entry["target"]["kind"] = "condition"
    with pytest.raises(ValueError, match="endpoint types"):
        validated_assertions({"assertions": [entry]}, entry["quote"])


def test_generic_inspection_is_not_a_numbered_incident():
    entry = assertion()
    entry["source"]["label"] = "The inspection"
    entry["quote"] = "The inspection recommends MP-017 to review the finding."
    with pytest.raises(ValueError, match="explicit ID"):
        validated_assertions({"assertions": [entry]}, entry["quote"])


def test_explicit_asset_aliases_merge_and_generic_parts_stay_scoped():
    pump = Endpoint(kind="equipment", label="Pump P-101")
    alias = Endpoint(kind="equipment", label="P101")
    part = Endpoint(kind="component", label="mechanical seal")
    assert (
        entity_record(pump, "doc-a", None)["entity_id"]
        == (entity_record(alias, "doc-b", None)["entity_id"])
    )
    assert (
        entity_record(part, "doc-a", "P101")["entity_id"]
        != (entity_record(part, "doc-b", "P102")["entity_id"])
    )


def test_fusion_deduplicates_and_graph_scope_intersects_user_filters():
    assert reciprocal_rank_fusion(["a", "b", "a"], ["b", "c"]) == ["b", "a", "c"]
    options = RetrievalOptions(mode="combined", filters=QueryFilters(ingestion_modes=["rag_only"]))
    assert scope_filters(options, graph=True) == [{"match_none": {}}]
    assert scope_filters(options) == [{"terms": {"metadata.ingestion_mode": ["rag_only"]}}]


def test_answer_rejects_unknown_citation_and_unqualified_insufficient_claims():
    evidence = [Evidence("S1", "id", "source text", "manual.pdf", [1], "", "", "rag_only")]
    valid = CitedAnswer(status="answered", claims=[Claim(text="Verified", citations=["S1"])])
    assert validate_answer(valid, evidence) == valid
    invalid = CitedAnswer(status="answered", claims=[Claim(text="Unknown", citations=["S2"])])
    with pytest.raises(ProviderResponseError, match="outside"):
        validate_answer(invalid, evidence)
    with pytest.raises(ProviderResponseError, match="contained claims"):
        validate_answer(valid.model_copy(update={"status": "insufficient"}), evidence)
