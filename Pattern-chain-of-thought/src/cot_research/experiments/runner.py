"""Execute resumable experiments with shared budgets and bounded tools."""
import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path
from threading import Event

from pydantic import ValidationError

from cot_research.llm.budget import BudgetExceeded, exclusive_run
from cot_research.config import ConfigurationError, experiment_config
from cot_research.experiments.evaluate import evaluate
from cot_research.experiments.freeze import verify_freeze
from cot_research.llm.gateway import GatewayError, LLMGateway, create_gateway
from cot_research.experiments.prompts import CONDITIONS, experiment_conditions, messages
from cot_research.models import Answer, Question
from cot_research.storage import digest, now, read_json, write_json
from cot_research.experiments.calculations import TOOL_SPEC, calculate



def execute(question: Question, packet: dict, condition: str, repetition: int, llm: LLMGateway,
            config: dict, freeze_hash: str, mode: str = "live") -> dict:
    run_id = f"{question.id}-{condition}-r{repetition}"
    conversation = messages(question, packet, condition)
    record = {"run_id": run_id, "question_id": question.id, "ticker": question.ticker, "split": question.split,
              "family": question.family, "condition": condition, "repetition": repetition, "started_at": now(),
              "mode": mode, "freeze_hash": freeze_hash, "prompt_hash": digest(conversation), "packet_hash": digest(packet),
              "messages": conversation.copy(), "calls": [], "tool_results": [], "status": "started"}
    tools = TOOL_SPEC if CONDITIONS[condition]["tools"] else None
    try:
        for turn in range(config["max_tool_rounds"] + 1):
            response = llm.complete(conversation, tools if turn < config["max_tool_rounds"] else None, run_id)
            record["calls"].append(response)
            assistant = response["message"]
            conversation.append(assistant)
            tool_calls = assistant.get("tool_calls", [])
            if tool_calls:
                if not tools or len(tool_calls) > 4 or turn >= config["max_tool_rounds"]:
                    raise ValueError("Tool-call limit exceeded or tool unavailable.")
                for call in tool_calls:
                    try:
                        if call["function"]["name"] != "calculate":
                            raise ValueError("Unknown tool.")
                        result = {"result": calculate(json.loads(call["function"]["arguments"]))}
                    except (ValueError, ValidationError, TypeError):
                        result = {"error": "Invalid or unsupported calculation arguments."}
                    record["tool_results"].append({"call_id": call["id"], **result})
                    conversation.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
                continue
            if response["finish_reason"] != "stop":
                raise ValueError("Provider answer did not finish normally.")
            answer = Answer.model_validate_json(assistant.get("content") or "")
            record.update(status="completed", answer=answer.model_dump(mode="json"))
            break
        else:
            record.update(status="invalid_answer", error="Tool loop exhausted.")
    except BudgetExceeded:
        record.update(status="budget_stopped", error="Cumulative authorized budget cannot cover another request.")
    except GatewayError as exc:
        record.update(status="api_error", error=str(exc))
    except (ValueError, ValidationError, TypeError):
        record.update(status="invalid_answer", error="Answer/schema/tool validation failed; raw validation details omitted.")
    record["finished_at"] = now()
    record["estimated_upper_cost_usd"] = str(sum((Decimal(x["estimated_upper_cost_usd"]) for x in record["calls"]), Decimal(0)))
    record["latency_seconds"] = sum(x["latency_seconds"] for x in record["calls"])
    record["evaluation"] = evaluate(record, question, packet)
    return record


def run(root: Path, split: str = "development", limit: int | None = None, question_id: str | None = None) -> dict:
    if split not in {"development", "validation", "test", "all"}:
        raise ConfigurationError("split must be development, validation, test, or all.")
    if limit is not None and limit < 1:
        raise ConfigurationError("limit must be positive.")
    with exclusive_run(root):
        config = experiment_config(root)
        frozen = verify_freeze(root)
        llm, ledger = create_gateway(root, config)
        questions = [Question.model_validate(q) for q in read_json(root / "data/benchmark/questions.json") if split == "all" or q["split"] == split]
        if question_id is not None:
            questions = [q for q in questions if q.id == question_id]
            if not questions:
                raise ConfigurationError("Question ID is not present in the selected benchmark split.")
        jobs = [(q, c, r) for q in questions for c in experiment_conditions(config) for r in range(1, config["repetitions"] + 1)]
        random.Random(config["seed"]).shuffle(jobs)
        folder = root / "results" / config["experiment_id"]
        folder.mkdir(parents=True, exist_ok=True)
        freeze_hash = digest(frozen)
        for path in folder.glob("*.json"):
            old = read_json(path)
            if "run_id" not in old:
                continue
            if old.get("freeze_hash") != freeze_hash:
                raise ConfigurationError("Existing run artifacts belong to a different experiment freeze.")
            for call in old["calls"]:
                if llm.observed_model is not None and llm.observed_model != call["provider_model"]:
                    raise ConfigurationError("Existing batch contains different provider model identifiers.")
                llm.observed_model = call["provider_model"]
        def pending(q, c, r):
            path = folder / f"{q.id}-{c}-r{r}.json"
            return not path.exists() or (c == "S" and read_json(path).get("status") == "started")
        jobs = [(q, c, r) for q, c, r in jobs if pending(q, c, r)]
        if limit is not None:
            jobs = jobs[:limit]
        stopped = Event()
        def work(job):
            if stopped.is_set():
                return None
            q, c, r = job
            evidence = read_json(root / "data/benchmark/packets" / f"{q.ticker}.json")
            if c == "S":
                from cot_research.experiments.staged.workflow import execute_staged
                destination = folder / f"{q.id}-{c}-r{r}.json"
                resume = read_json(destination) if destination.exists() else None
                record = execute_staged(q, evidence, r, llm, config, freeze_hash, root,
                                        checkpoint=lambda state: write_json(destination, state), resume=resume)
            else:
                record = execute(q, evidence, c, r, llm, config, freeze_hash)
            write_json(folder / f"{record['run_id']}.json", record)
            if record["status"] in {"budget_stopped", "api_error"}:
                stopped.set()
            return record["status"]
        counts = {}
        with ThreadPoolExecutor(max_workers=config.get("workers", 1)) as pool:
            futures = [pool.submit(work, job) for job in jobs]
            for index, future in enumerate(as_completed(futures), 1):
                status = future.result()
                if status is not None:
                    counts[status] = counts.get(status, 0) + 1
                if index % 10 == 0 or index == len(futures):
                    print(json.dumps({"split": split, "accounted_jobs": index, "scheduled_new": len(jobs), "counts": counts,
                                      "cumulative_upper_usd": str(ledger.total())}), flush=True)
        return {"counts": counts, "scheduled_new": len(jobs), "cumulative_upper_usd": str(ledger.total())}
