"""Execute and checkpoint four explicit public reasoning stages."""
import copy
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ValidationError

from cot_research.experiments.evaluate import evaluate
from cot_research.experiments.staged.plan_executor import (
    StageValidationError, annotate_packet, execute_plan, selected_facts,
)
from cot_research.experiments.staged.models import CalculationPlan, EvidenceSelection, Verification
from cot_research.experiments.staged.prompt_loader import load_templates, stage_messages
from cot_research.llm.budget import BudgetExceeded
from cot_research.llm.gateway import GatewayError, LLMGateway
from cot_research.models import Answer, Question
from cot_research.storage import digest, now


class VerificationFailed(StageValidationError):
    pass


def execute_staged(question: Question, packet: dict, repetition: int, llm: LLMGateway, config: dict,
                   freeze_hash: str, root: Path, checkpoint: Callable[[dict], None] | None = None,
                   resume: dict | None = None, mode: str = "live", infer_value_keys: bool = False) -> dict:
    """Run the stages, optionally deriving numeric keys for unscored custom questions."""
    templates = load_templates(root)
    annotated, facts = annotate_packet(packet)
    run_id = f"{question.id}-S-r{repetition}"
    record = copy.deepcopy(resume) if resume else {
        "run_id": run_id, "question_id": question.id, "ticker": question.ticker, "split": question.split,
        "family": question.family, "condition": "S", "repetition": repetition, "started_at": now(),
        "mode": mode, "workflow": "staged", "freeze_hash": freeze_hash, "packet_hash": digest(packet),
        "prompt_hash": digest(templates), "messages": [], "calls": [], "tool_results": [], "stages": [], "checks": [],
    }
    if (record["run_id"], record["freeze_hash"], record["packet_hash"], record["prompt_hash"]) != (
            run_id, freeze_hash, digest(packet), digest(templates)):
        raise StageValidationError("Interrupted run does not match the current frozen inputs.")
    record["status"] = "started"
    record.pop("error", None)
    record.pop("answer", None)
    record["checks"] = []

    def save():
        record["estimated_upper_cost_usd"] = str(sum((Decimal(c["estimated_upper_cost_usd"]) for c in record["calls"]), Decimal(0)))
        record["latency_seconds"] = sum(c["latency_seconds"] for c in record["calls"])
        record["evaluation"] = evaluate(record, question, packet)
        if checkpoint:
            checkpoint(record)

    def guard(name: str, passed: bool):
        record["checks"].append({"check": name, "passed": passed})
        save()
        if not passed:
            raise VerificationFailed(name)

    def stage(name: str, model: type[BaseModel], payload: dict):
        conversation = stage_messages(name, payload, model, templates)
        previous = next((s for s in record["stages"] if s["name"] == name), None)
        if previous and previous["prompt_hash"] != digest(conversation):
            raise StageValidationError("Interrupted stage prompt does not match its checkpoint.")
        item = previous or {"name": name, "prompt_hash": digest(conversation), "messages": conversation,
                            "started_at": now(), "status": "started"}
        if previous is None:
            record["stages"].append(item)
        if not record["messages"]:
            record["messages"] = conversation
        save()
        response = item.get("call")
        if response is None:
            response = llm.complete(conversation, None, f"{run_id}:{name}")
            item["call"] = response
            record["calls"].append(response)
            save()
        if response["finish_reason"] != "stop" or response["message"].get("tool_calls"):
            raise StageValidationError("Stage output was truncated or returned an unexpected tool call.")
        output = model.model_validate_json(response["message"].get("content") or "")
        item.update(status="completed", output=output.model_dump(mode="json"), finished_at=now())
        save()
        return output

    save()
    required_keys = sorted(question.expected)
    public_question = {"question": question.prompt, "required_value_keys": None if infer_value_keys else required_keys}
    try:
        selection = stage("evidence", EvidenceSelection, {**public_question, "evidence_packet": annotated})
        chosen = selected_facts(selection, annotated, facts)
        record["stages"][0]["source_facts"] = list(chosen.values())
        plan = stage("calculate", CalculationPlan, {**public_question, "selected_facts": list(chosen.values()),
                     "selection_limitations": selection.limitations, "calculation_limit": config.get("max_calculations", 40)})
        if infer_value_keys:
            required_keys = [calculation.key for calculation in plan.calculations]
            public_question["required_value_keys"] = required_keys
        values, calculations = execute_plan(plan, chosen, required_keys, config.get("max_calculations", 40))
        record["tool_results"] = calculations
        record["stages"][1]["executed_calculations"] = calculations
        record["stages"][1]["calculated_values"] = values
        save()
        verification = stage("verify", Verification, {**public_question, "evidence_packet": annotated,
                             "selection": selection.model_dump(mode="json"), "plan": plan.model_dump(mode="json"),
                             "executed_calculations": calculations, "calculated_values": values})
        known_ids = {e["id"] for e in packet["evidence"]}
        known_references = known_ids | set(facts) | {fact["row_id"] for fact in facts.values()}
        guard("Verification uses known source references", all(set(c.evidence_ids) <= known_references for c in verification.checks))
        guard("Verifier found no failed checks", verification.verdict != "revise" and all(c.status != "fail" for c in verification.checks))
        guard("Passing verdict has no unknown checks", verification.verdict != "pass" or all(c.status == "pass" for c in verification.checks))
        answer = stage("answer", Answer, {**public_question, "evidence_packet": annotated,
                       "selection": selection.model_dump(mode="json"), "executed_calculations": calculations,
                       "calculated_values": values, "verification": verification.model_dump(mode="json")})
        guard("Final numeric keys match the requested keys", set(answer.values) == set(values))
        guard("Final values match executed calculations", all(answer.values[k] == Decimal(v) for k, v in values.items()))
        guard("Final period and unit match the source packet", answer.period == packet["period"] and answer.unit == packet["unit"])
        guard("Final citations are known source IDs", bool(answer.citations) and set(answer.citations) <= known_ids)
        tables = {fact["evidence_id"] for fact in chosen.values()}
        guard("Numeric answers cite their source table", not values or bool(set(answer.citations) & tables))
        guard("Insufficient evidence is disclosed", verification.verdict != "insufficient_evidence" or bool(answer.limitations.strip()))
        record.update(status="completed", answer=answer.model_dump(mode="json"))
    except BudgetExceeded:
        record.update(status="budget_stopped", error="The cumulative budget cannot cover another stage request.")
    except GatewayError as exc:
        record.update(status="api_error", error=str(exc))
    except VerificationFailed as exc:
        record.update(status="verification_failed", error=str(exc))
    except (StageValidationError, ValidationError, ValueError, TypeError):
        record.update(status="invalid_answer", error="Stage schema, source-reference, or calculation validation failed.")
    if record["status"] != "completed" and record["stages"]:
        record["stages"][-1]["status"] = "failed"
    record["finished_at"] = now()
    save()
    return record
