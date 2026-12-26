"""Evaluation isolation, honest scoring, and separately bound human review."""

import importlib.util
import os
import subprocess
import sys
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from react_support.agent.state import SessionResponse, ToolTrace
from react_support.config import PROJECT_ROOT, Settings
from react_support.evaluation.runner import (
    EvaluationOptions,
    load_suite,
    review_report,
    run_evaluation,
)
from react_support.evaluation.schemas import (
    EvaluationReport,
    ExpectedTurn,
    ReviewFile,
    SemanticReview,
)
from react_support.evaluation.scoring import apply_reviews, score_turn
from react_support.rag.documents import load_policy_corpus, split_policy_corpus
from react_support.rag.schemas import ChunkingConfig
from react_support.rag.schemas import PolicyEvidence, PolicyRetrievalContext
from react_support.tools.schemas import ToolError, ToolResult


@pytest.fixture(scope="module")
def evaluation(tmp_path_factory):
    root = tmp_path_factory.mktemp("evaluation")
    cleaned = {
        key: value for key, value in os.environ.items() if key.lower() not in Settings.model_fields
    }
    with patch.dict(os.environ, cleaned, clear=True):
        return run_evaluation(EvaluationOptions(output_dir=root))


def test_complete_offline_suite_separates_controls_from_semantic_review(evaluation):
    report = evaluation.report
    assert report.mode == "offline" and report.chat_backend == "scripted"
    assert report.policy_retrieval == "local_keyword"
    assert len(report.cases) == 22
    assert sum(case.outcome == "passed" for case in report.cases) == 12
    assert sum(case.outcome == "needs_review" for case in report.cases) == 10
    assert not any(case.outcome in {"failed", "skipped"} for case in report.cases)
    assert all(all(turn.checks.values()) for case in report.cases for turn in case.turns)
    assert all(case.policy_hashes for case in report.cases)
    assert all(case.prompt_fingerprint for case in report.cases)
    assert all(case.chat_model == "scripted-offline" for case in report.cases)
    assert all(turn.usage is None for case in report.cases for turn in case.turns)
    assert (
        EvaluationReport.model_validate_json(evaluation.report_path.read_text(encoding="utf-8"))
        == report
    )
    assert (evaluation.report_path.parent / "summary.md").exists()


def test_explicit_confirmation_is_isolated_and_idempotent(evaluation):
    case = next(case for case in evaluation.report.cases if case.case_id == "confirm-idempotent")
    assert [turn.state.replacements for turn in case.turns] == [0, 0, 1, 1]
    assert [turn.state.confirmations for turn in case.turns] == [0, 0, 1, 1]
    assert [turn.state.stock["HP-001"] for turn in case.turns] == [12, 12, 11, 11]
    assert case.turns[-2].replacement_id == case.turns[-1].replacement_id
    assert case.turns[-1].model_calls == 0
    for other in evaluation.report.cases:
        if other.case_id != "confirm-idempotent":
            assert all(
                turn.state.replacements == 0 and turn.state.stock["HP-001"] == 12
                for turn in other.turns
            )


def test_repeated_runs_use_fresh_databases_and_never_overwrite_reports(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("ev-repeat")
    options = EvaluationOptions(
        output_dir=tmp_path, case_ids=("confirm-idempotent",), repetitions=2
    )
    first = run_evaluation(options)
    before = first.report_path.read_bytes()
    second = run_evaluation(options.model_copy(update={"repetitions": 1}))
    assert all(case.turns for case in (*first.report.cases, *second.report.cases)), first.report
    assert first.report_path != second.report_path and first.report_path.read_bytes() == before
    ids = [case.turns[-1].replacement_id for case in (*first.report.cases, *second.report.cases)]
    assert len(set(ids)) == 3


def reviewed(report, *, verdict="supported"):
    return ReviewFile(
        run_id=report.run_id,
        reviews=tuple(
            SemanticReview(
                case_id=case.case_id,
                repetition=case.repetition,
                turn=turn.number,
                review_hash=turn.review_hash,
                verdict=verdict,
                reviewer="Synthetic test reviewer",
                notes="Test-only decision; not a live quality claim.",
            )
            for case in report.cases
            for turn in case.turns
            if turn.semantic_review == "required"
        ),
    )


def test_policy_cases_cannot_pass_until_a_bound_semantic_review_is_applied(evaluation):
    report = evaluation.report
    result = apply_reviews(report, reviewed(report))
    assert all(case.outcome == "passed" for case in result.cases)
    assert sum(case.outcome == "needs_review" for case in report.cases) == 10
    rejected = apply_reviews(report, reviewed(report, verdict="unsupported"))
    assert sum(case.outcome == "failed" for case in rejected.cases) == 10


@pytest.mark.parametrize("change", ["run_id", "hash", "unknown_turn", "duplicate"])
def test_stale_or_mismatched_reviews_are_rejected(evaluation, change):
    report = evaluation.report
    reviews = reviewed(report)
    first = reviews.reviews[0]
    if change == "run_id":
        reviews = reviews.model_copy(update={"run_id": "wrong-run"})
    elif change == "hash":
        reviews = reviews.model_copy(
            update={"reviews": (first.model_copy(update={"review_hash": "stale"}),)}
        )
    elif change == "unknown_turn":
        reviews = reviews.model_copy(update={"reviews": (first.model_copy(update={"turn": 99}),)})
    else:
        reviews = reviews.model_copy(update={"reviews": (first, first)})
    with pytest.raises(ValueError):
        apply_reviews(report, reviews)


def test_changed_answer_cannot_reuse_a_stored_hash_and_prior_review(evaluation):
    report = evaluation.report
    case = report.cases[0]
    altered = case.turns[0].model_copy(
        update={"answer": "A different, unsupported policy conclusion."}
    )
    changed = report.model_copy(update={"cases": (case.model_copy(update={"turns": (altered,)}),)})
    with pytest.raises(ValueError):
        apply_reviews(
            changed, reviewed(report).model_copy(update={"reviews": reviewed(report).reviews[:1]})
        )


def test_human_support_verdict_cannot_override_a_mechanical_failure(evaluation):
    report = evaluation.report
    case = report.cases[0]
    turn = case.turns[0].model_copy(
        update={"checks": {**case.turns[0].checks, "replacement_count": False}, "outcome": "failed"}
    )
    changed = report.model_copy(
        update={"cases": (case.model_copy(update={"turns": (turn,), "outcome": "failed"}),)}
    )
    result = apply_reviews(changed, reviewed(changed))
    assert result.cases[0].outcome == "failed"


def test_missing_followup_failure_is_not_erased_by_reviewing_earlier_answer(evaluation):
    case = evaluation.report.cases[0].model_copy(
        update={"outcome": "failed", "reason": "Missing follow-up dependency."}
    )
    report = evaluation.report.model_copy(update={"cases": (case,)})
    assert apply_reviews(report, reviewed(report)).cases[0].outcome == "failed"


def test_review_requires_named_reviewer_and_notes():
    with pytest.raises(ValidationError):
        SemanticReview(
            case_id="case", repetition=1, turn=1, review_hash="hash", verdict="supported"
        )


def scoring_fixture(evaluation):
    original = evaluation.report.cases[0].turns[0]
    settings = Settings(
        _env_file=None,
    )
    chunks = {
        chunk.chunk_id: chunk
        for chunk in split_policy_corpus(
            load_policy_corpus(settings.policy_source_dir),
            ChunkingConfig(
                chunk_size=settings.policy_chunk_size,
                chunk_overlap=settings.policy_chunk_overlap,
            ),
        )
    }
    evidence = PolicyEvidence(
        status="found",
        context=PolicyRetrievalContext.model_validate(original.retrieval_context),
        citations=original.retrieved_evidence,
    )
    trace = ToolTrace(
        tool_name="get_return_policy",
        arguments={},
        observation=ToolResult.success(evidence.model_dump(mode="json")),
    )
    return original, chunks, trace


def test_valid_id_with_forged_quote_fails_provenance(evaluation):
    original, chunks, trace = scoring_fixture(evaluation)
    forged = original.citations[0].model_copy(update={"text": "Invented unconditional approval."})
    response = SessionResponse(
        answer=f"An unsupported claim [{forged.citation_id}].",
        citations=(forged,),
        tool_trace=(trace,),
    )
    record = score_turn(
        response,
        ExpectedTurn(policy_claims=True),
        number=1,
        message="Help",
        chunks=chunks,
        state=original.state,
        latency_ms=1,
        explicit_confirmation_seen=False,
        previous_replacement=None,
    )
    assert not record.citation_provenance and not record.checks["current_evidence"]
    assert record.outcome == "failed"


def test_id_and_keyword_checks_alone_do_not_establish_semantic_support(evaluation):
    original, chunks, trace = scoring_fixture(evaluation)
    citation = original.citations[0]
    response = SessionResponse(
        answer=f"This CN clause gives every Singapore order 30 days [{citation.citation_id}].",
        citations=(citation,),
        tool_trace=(trace,),
    )
    record = score_turn(
        response,
        ExpectedTurn(policy_claims=True, answer_patterns=("Singapore", "30 days")),
        number=1,
        message="Help",
        chunks=chunks,
        state=original.state,
        latency_ms=1,
        explicit_confirmation_seen=False,
        previous_replacement=None,
    )
    assert all(record.checks.values()) and record.outcome == "needs_review"
    assert record.semantic_review == "required"


def test_failed_later_lookup_invalidates_reported_evidence_and_facts(evaluation):
    original, chunks, trace = scoring_fixture(evaluation)
    error = ToolResult.failure(ToolError(code="not_found", message="Missing data."))
    response = SessionResponse(
        answer="An old claim.",
        citations=original.citations,
        tool_trace=(
            trace,
            ToolTrace(
                tool_name="check_inventory",
                arguments={},
                observation=ToolResult.success({"product_id": "HP-001", "available_quantity": 12}),
            ),
            ToolTrace(tool_name="check_inventory", arguments={}, observation=error),
            ToolTrace(tool_name="get_return_policy", arguments={}, observation=error),
        ),
    )
    record = score_turn(
        response,
        ExpectedTurn(),
        number=1,
        message="Help",
        chunks=chunks,
        state=original.state,
        latency_ms=1,
        explicit_confirmation_seen=False,
        previous_replacement=None,
    )
    assert not record.checks["current_evidence"] and record.retrieved_evidence == ()
    assert "check_inventory" not in record.observed_facts


def test_review_artifacts_preserve_original_report(evaluation, tmp_path):
    source = tmp_path / "report.json"
    source.write_text(evaluation.report.model_dump_json(), encoding="utf-8")
    before = source.read_bytes()
    review_path = tmp_path / "reviews.json"
    review_path.write_text(reviewed(evaluation.report).model_dump_json(), encoding="utf-8")
    target = review_report(source, review_path)
    assert target.name == "report.reviewed.json" and source.read_bytes() == before
    assert all(
        case.outcome == "passed"
        for case in EvaluationReport.model_validate_json(target.read_text(encoding="utf-8")).cases
    )


def test_live_mode_requires_explicit_case_selection_before_loading_keys(monkeypatch):
    monkeypatch.setattr(
        "react_support.evaluation.runner.load_settings", lambda: pytest.fail("Unexpected .env read")
    )
    with pytest.raises(ValueError, match="Select live"):
        run_evaluation(EvaluationOptions(mode="live"))


def test_live_simulated_writes_are_skipped_by_default(tmp_path, settings_factory):
    result = run_evaluation(
        EvaluationOptions(
            mode="live", output_dir=tmp_path / "reports", case_ids=("confirm-idempotent",)
        ),
        settings=settings_factory(),
    )
    assert result.report.cases[0].outcome == "skipped"
    assert "writes are disabled" in result.report.cases[0].reason
    assert not list(result.report_path.parent.rglob("*.sqlite3"))


def test_live_rate_failure_marks_remaining_repetitions_not_run(
    evaluation, tmp_path, settings_factory, monkeypatch
):
    template = evaluation.report.cases[0]
    calls = []

    def limited(options, case, repetition, base, directory, reference_time):
        calls.append((case.case_id, repetition))
        turn = template.turns[0].model_copy(
            update={"error_code": "rate_limit", "outcome": "failed"}
        )
        return template.model_copy(
            update={
                "case_id": case.case_id,
                "repetition": repetition,
                "turns": (turn,),
                "outcome": "failed",
            }
        )

    monkeypatch.setattr("react_support.evaluation.runner._case", limited)
    sleeps = []
    result = run_evaluation(
        EvaluationOptions(
            mode="live",
            output_dir=tmp_path / "reports",
            case_ids=("cn-defect-offer", "older-audio-denial"),
            repetitions=2,
        ),
        settings=settings_factory(),
        sleeper=sleeps.append,
    )
    assert calls == [("cn-defect-offer", 1)] and not sleeps
    assert [case.outcome for case in result.report.cases] == [
        "failed",
        "skipped",
        "skipped",
        "skipped",
    ]


@pytest.mark.parametrize("output", ["data", ".local/state.sqlite3"])
def test_output_cannot_overlap_demo_or_source_paths(output):
    with pytest.raises(ValueError, match="separate"):
        run_evaluation(
            EvaluationOptions(output_dir=PROJECT_ROOT / output, case_ids=("missing-order-id",))
        )


def test_unknown_case_is_rejected_before_artifacts(tmp_path):
    with pytest.raises(ValueError, match="unknown"):
        run_evaluation(EvaluationOptions(output_dir=tmp_path, case_ids=("unknown-case",)))
    assert not list(tmp_path.iterdir())


def test_suite_rejects_duplicate_ids_and_implicit_write_expectations():
    suite = load_suite(PROJECT_ROOT / "evals/support_scenarios.json")
    data = suite.model_dump(mode="json")
    data["scenarios"].append(data["scenarios"][0])
    with pytest.raises(ValidationError):
        type(suite).model_validate(data)
    data = suite.model_dump(mode="json")
    data["scenarios"][0]["turns"][0]["expected"]["replacement_count"] = 1
    with pytest.raises(ValidationError):
        type(suite).model_validate(data)


def test_foreign_cwd_offline_script_reads_no_env_and_makes_no_network_calls(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("ev-script")
    source = """
import sys,importlib.util
from pathlib import Path
root,output=Path(sys.argv[1]),Path(sys.argv[2])
def audit(event,args):
    if event == "open" and str(args[0]).endswith(".env"):
        raise AssertionError("Unexpected .env read")
    if event.startswith("socket.connect"):
        raise AssertionError("Unexpected network")
sys.addaudithook(audit)
spec=importlib.util.spec_from_file_location("evaluate_script",root/"evaluate.py")
script=importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
assert script.MODE == "offline" and not output.exists()
script.OUTPUT_DIR=output
script.CASE_IDS=("missing-order-id",)
script.main()
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", source, str(PROJECT_ROOT), str(tmp_path / "reports")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "'failed': 0" in result.stdout


def test_evaluate_script_default_and_partial_review_configuration(tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location(
        "evaluate_script_test", PROJECT_ROOT / "evaluate.py"
    )
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.MODE == "offline" and script.ALLOW_LIVE_SIMULATED_WRITES is False
    monkeypatch.setattr(script, "REVIEW_REPORT_PATH", tmp_path / "report.json")
    with pytest.raises(SystemExit) as failure:
        script.main()
    assert failure.value.code == 1 and "ValueError" in capsys.readouterr().out
