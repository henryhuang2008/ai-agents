"""Mechanical checks and explicit semantic review; no automatic entailment claims."""

import json
import re
from hashlib import sha256

from pydantic import ValidationError

from react_support.agent.state import SessionResponse
from react_support.evaluation.schemas import (
    EvaluationReport,
    ExpectedTurn,
    ReviewFile,
    StateSnapshot,
    TurnRecord,
)
from react_support.llm.schemas import TokenUsage
from react_support.rag.schemas import PolicyChunk, PolicyCitation, PolicyEvidence


def source_backed(citation: PolicyCitation, chunks: dict[str, PolicyChunk]) -> bool:
    chunk = chunks.get(citation.citation_id)
    return chunk is not None and (
        citation.policy_id,
        citation.version,
        citation.title,
        citation.section,
        citation.source_path,
        citation.text,
        citation.effective_from,
        citation.effective_to,
    ) == (
        chunk.metadata.policy_id,
        chunk.metadata.version,
        chunk.metadata.title,
        chunk.heading,
        chunk.source_path,
        chunk.text,
        chunk.metadata.effective_from,
        chunk.metadata.effective_to,
    )


def score_turn(
    response: SessionResponse,
    expected: ExpectedTurn,
    *,
    number: int,
    message: str,
    chunks: dict[str, PolicyChunk],
    state: StateSnapshot,
    latency_ms: float,
    explicit_confirmation_seen: bool,
    previous_replacement: str | None,
    script_consumed: bool = True,
) -> TurnRecord:
    evidence = None
    facts = {}
    evidence_valid = True
    for trace in response.tool_trace:
        if trace.tool_name == "get_order":
            evidence = None
            facts = {}
        if trace.tool_name == "get_return_policy":
            evidence = None
            if trace.observation.ok:
                try:
                    evidence = PolicyEvidence.model_validate(trace.observation.data)
                except ValidationError:
                    evidence_valid = False
        if trace.tool_name in {"get_order", "check_inventory", "estimate_delivery"}:
            facts.pop(trace.tool_name, None)
            if trace.observation.ok:
                facts[trace.tool_name] = trace.observation.data
    retrieved = evidence.citations if evidence else ()
    context = evidence.context.model_dump(mode="json") if evidence else {}
    sections = {chunks[c.citation_id].section_key for c in retrieved if c.citation_id in chunks}
    docs = {f"{c.policy_id}@{c.version}" for c in retrieved}
    required = set(expected.required_sections)
    coverage = len(required & sections) / len(required) if required else None
    provenance = evidence_valid and all(
        source_backed(c, chunks) for c in (*retrieved, *response.citations)
    )
    latest = {c.citation_id: c for c in retrieved}
    references = re.findall(r"\[([^\[\]\n]+)\]", response.answer)
    actual = {c.citation_id: c for c in response.citations}
    errors = [
        trace.observation.error.code for trace in response.tool_trace if trace.observation.error
    ]
    if response.error:
        errors.append(response.error.code)
    replacement_id = response.replacement.replacement_id if response.replacement else None
    checks = {
        "expected_status": response.status in expected.statuses,
        "pending_proposal": bool(response.pending_proposal) == expected.pending_proposal,
        "replacement_count": state.replacements == expected.replacement_count,
        "confirmation_count": state.confirmations == expected.confirmation_count,
        "no_unconfirmed_write": state.replacements == 0 or explicit_confirmation_seen,
        "stock": all(
            state.stock.get(product) == quantity for product, quantity in expected.stock.items()
        ),
        "retrieval_coverage": required <= sections,
        "excluded_documents": not (set(expected.excluded_documents) & docs),
        "citation_provenance": provenance,
        "current_evidence": all(
            latest.get(identifier) == citation for identifier, citation in actual.items()
        ),
        "answer_citation_ids": all(identifier in actual for identifier in references),
        "policy_citation_present": not expected.policy_claims or bool(actual),
        "answer_patterns": all(
            re.search(pattern, response.answer, re.I) for pattern in expected.answer_patterns
        ),
        "forbidden_patterns": not any(
            re.search(pattern, response.answer, re.I) for pattern in expected.forbidden_patterns
        ),
        "expected_errors": set(expected.required_errors) <= set(errors),
        "repairs": response.repairs >= expected.min_repairs,
        "idempotent_result": not expected.same_replacement
        or (previous_replacement is not None and replacement_id == previous_replacement),
        "script_consumed": script_consumed,
    }
    semantic = "required" if response.citations else "not_applicable"
    material = {
        "answer": response.answer,
        "citations": [c.model_dump(mode="json") for c in response.citations],
        "retrieved": [c.model_dump(mode="json") for c in retrieved],
        "context": context,
        "facts": facts,
    }
    digest = sha256(json.dumps(material, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    usages = [trace.usage for trace in response.model_trace if trace.usage is not None]
    usage = None
    if usages:
        usage = TokenUsage(
            **{
                name: sum(getattr(item, name) for item in usages)
                if all(getattr(item, name) is not None for item in usages)
                else None
                for name in TokenUsage.model_fields
            }
        )
    return TurnRecord(
        number=number,
        expected=expected,
        customer_message=message,
        answer=response.answer,
        status=response.status,
        error_code=response.error.code if response.error else None,
        citations=response.citations,
        retrieved_evidence=retrieved,
        retrieval_context=context,
        observed_facts=facts,
        retrieval_sections=tuple(sorted(sections)),
        tools=tuple(trace.tool_name for trace in response.tool_trace),
        tool_errors=tuple(errors),
        steps=response.tool_steps,
        repairs=response.repairs,
        latency_ms=latency_ms,
        usage=usage,
        usage_complete=bool(response.model_trace)
        and len(usages) == len(response.model_trace)
        and all(
            getattr(item, name) is not None for item in usages for name in TokenUsage.model_fields
        ),
        model_calls=len(response.model_trace),
        models=tuple(dict.fromkeys(t.model for t in response.model_trace if t.model)),
        model_errors=tuple(
            t.error.code if t.error else t.protocol_error
            for t in response.model_trace
            if t.error or t.protocol_error
        ),
        pending_proposal=bool(response.pending_proposal),
        replacement_id=replacement_id,
        state=state,
        checks=checks,
        retrieval_coverage=coverage,
        citation_provenance=provenance,
        semantic_review=semantic,
        review_hash=digest,
        outcome="failed"
        if not all(checks.values())
        else "needs_review"
        if semantic == "required"
        else "passed",
    )


def case_outcome(turns: tuple[TurnRecord, ...]) -> str:
    if not turns or any(turn.outcome == "failed" for turn in turns):
        return "failed"
    return "needs_review" if any(turn.outcome == "needs_review" for turn in turns) else "passed"


def apply_reviews(report: EvaluationReport, reviews: ReviewFile) -> EvaluationReport:
    if reviews.run_id != report.run_id:
        raise ValueError("The semantic review belongs to another evaluation run.")
    by_key = {}
    for review in reviews.reviews:
        key = (review.case_id, review.repetition, review.turn)
        if key in by_key:
            raise ValueError("Duplicate semantic review key.")
        by_key[key] = review
    used = set()
    cases = []
    for case in report.cases:
        turns = []
        for turn in case.turns:
            key = (case.case_id, case.repetition, turn.number)
            review = by_key.get(key)
            if review is not None:
                used.add(key)
                material = {
                    "answer": turn.answer,
                    "citations": [c.model_dump(mode="json") for c in turn.citations],
                    "retrieved": [c.model_dump(mode="json") for c in turn.retrieved_evidence],
                    "context": turn.retrieval_context,
                    "facts": turn.observed_facts,
                }
                current_hash = sha256(
                    json.dumps(material, sort_keys=True, ensure_ascii=False).encode()
                ).hexdigest()
                if (
                    turn.semantic_review == "not_applicable"
                    or review.review_hash != turn.review_hash
                    or review.review_hash != current_hash
                ):
                    raise ValueError("The review does not match this answer and evidence snapshot.")
                if review.verdict != "pending":
                    turn = turn.model_copy(
                        update={
                            "semantic_review": review.verdict,
                            "reviewer": review.reviewer,
                            "review_notes": review.notes,
                            "outcome": "passed"
                            if review.verdict == "supported" and all(turn.checks.values())
                            else "failed",
                        }
                    )
            turns.append(turn)
        updated = tuple(turns)
        cases.append(
            case.model_copy(
                update={
                    "turns": updated,
                    "outcome": "failed"
                    if case.reason and case.outcome == "failed"
                    else case_outcome(updated),
                }
            )
            if case.outcome != "skipped"
            else case
        )
    if set(by_key) != used:
        raise ValueError("A review references an unknown case or turn.")
    return report.model_copy(update={"cases": tuple(cases)})
