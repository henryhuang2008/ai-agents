"""Bound recovery across grounding, generation, and restricted execution."""

from dataclasses import dataclass, replace
from math import floor
from threading import Event, Timer
from time import monotonic

import psycopg

from .execution.policy import QueryDenied
from .execution.runner import ExecutionError, QueryLimits, execute_proposal
from .generation.__main__ import reporting_coverage
from .generation.contract import SQLProposal
from .generation.proposal import generate_proposal
from .grounding.__main__ import get_context, get_grounder, load_grounding_rules
from .grounding.providers import BailianSettings, DeepSeekSettings, ProviderError, deepseek_model, env
from .grounding.retrieval import IndexNotReady, match_rule

CORRECTIONS = {
    "invalid_proposal": "Return a complete structured proposal with valid PostgreSQL syntax and correctly bound parameters.",
    "reference_error": "A referenced object or column could not be resolved. Choose identifiers from the supplied authorized context.",
    "insufficient_context": "Use the expanded authorized context. Preserve the question, metric, filters, and date range.",
}


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class RequestBudget:
    deadline: float
    max_requests: int
    requests: int = 0
    chat_requests: int = 0
    embedding_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_prompt_tokens: int = 0
    usage_responses: int = 0
    embedding_tokens: int = 0
    embedding_usage_responses: int = 0

    def remaining(self):
        seconds = self.deadline - monotonic()
        if seconds <= 0:
            raise BudgetExceeded()
        return seconds

    def reserve(self, timeout, *, chat=False):
        remaining = floor(self.remaining())
        if self.requests >= self.max_requests or remaining < 1:
            raise BudgetExceeded()
        self.requests += 1
        if chat:
            self.chat_requests += 1
        else:
            self.embedding_requests += 1
        return min(remaining, timeout)

    def record_usage(self, response):
        usage = getattr(getattr(response, "raw", None), "usage", None)
        if usage is None or usage.prompt_tokens is None or usage.completion_tokens is None:
            return
        self.usage_responses += 1
        self.prompt_tokens += usage.prompt_tokens
        self.completion_tokens += usage.completion_tokens
        self.cached_prompt_tokens += min(usage.prompt_tokens, getattr(usage, "prompt_cache_hit_tokens", 0) or 0)


@dataclass(frozen=True)
class RecoveryLimits:
    repairs: int = 1
    provider_requests: int = 7
    seconds: int = 30

    def __post_init__(self):
        if type(self.repairs) is not int or not 0 <= self.repairs <= 2:
            raise ValueError("Configure between zero and two repairs.")
        if not 1 <= self.provider_requests <= 7 or not 1 <= self.seconds <= 30:
            raise ValueError("Keep provider calls and the workflow deadline within pilot limits.")


def intersect_context(initial, fresh):
    objects = {
        name: item for name, item in fresh["objects"].items()
        if initial["objects"].get(name) == item
    }
    relationships = [
        edge for edge in fresh["relationships"] if edge in initial["relationships"]
        and edge["from_object"] in objects and edge["to_object"] in objects
    ]
    return {**fresh, "objects": objects, "relationships": relationships}


def summarize_result(result):
    count = len(result["rows"])
    if not count:
        return "The query returned no rows for the supplied filters."
    if count == 1 and len(result["columns"]) == 1:
        value = result["rows"][0][0]
        label = result["columns"][0]
        if value is None:
            return f"{label} is NULL for the supplied filters."
        if len(str(value)) <= 160:
            return f"{label} is {value}."
    if result["truncated"]:
        return f"Showing {count} rows. The configured result limit truncated the output."
    return f"The query returned {count} rows."


def run_query(question, profile, *, root, catalog_only=False, limits=RecoveryLimits(), clarification=None):
    question = question.strip()
    if clarification is not None:
        question = f"{question}\nUser clarification for unresolved details: {clarification.strip()}"
    if not question or len(question.encode("utf-8")) > 4096:
        raise ValueError("Supply a question of at most 4096 UTF-8 bytes.")
    started = monotonic()
    budget = RequestBudget(started + limits.seconds, limits.provider_requests)
    trace = {"model": env("DEEPSEEK_MODEL", "deepseek-flash"),
             "grounding_mode": "catalog_only" if catalog_only else "retrieval",
             "repairs": 0, "selected_objects": [], "phases": []}

    def finish(result):
        return {**result, "trace": {
            **trace, "outcome": result["status"], "elapsed_ms": round((monotonic() - started) * 1000),
            "provider_requests": budget.requests, "chat_requests": budget.chat_requests,
            "embedding_requests": budget.embedding_requests, "prompt_tokens": budget.prompt_tokens,
            "completion_tokens": budget.completion_tokens, "cached_prompt_tokens": budget.cached_prompt_tokens,
            "usage_responses": budget.usage_responses,
            "embedding_tokens": budget.embedding_tokens,
            "embedding_usage_responses": budget.embedding_usage_responses,
        }}

    def chat(messages, **kwargs):
        config = DeepSeekSettings.from_env()
        config = replace(config, timeout=budget.reserve(config.timeout, chat=True), retries=0)
        response = deepseek_model(config).chat(messages, **kwargs)
        budget.record_usage(response)
        return response

    try:
        initial = get_context(root, profile)
        trace.update(catalog_version=initial["catalog_version"], context_fingerprint=initial["context_fingerprint"])
        known = match_rule(question, profile, load_grounding_rules(root), clarified=clarification is not None)
        if known:
            status = "denied" if known.get("reason") == "access_denied" else known["status"]
            return finish({"status": status, "message": known["message"]})
        emerging = {**initial, "status": "ready"}
        if not catalog_only and initial["objects"]:
            settings = BailianSettings.from_env()
            settings = replace(settings, timeout=budget.reserve(settings.timeout), retries=0)
            grounder = get_grounder(root, settings)
            try:
                emerging = grounder.ground(initial, question, clarified=clarification is not None)
            finally:
                budget.embedding_tokens, budget.embedding_usage_responses = grounder.embedding.token_usage
            trace.update(embedding=emerging["embedding"], index_version=emerging["index_version"])
        trace["initial_objects"] = sorted(emerging.get("objects", {}))
        reason = "insufficient_context" if emerging.get("reason") == "insufficient_context" else None

        for attempt in range(limits.repairs + 1):
            trace["repairs"] = attempt
            if reason:
                trace["phases"].append(reason)
                if attempt == 0 and reason == "insufficient_context":
                    if limits.repairs:
                        continue
                    return finish({"status": "unsupported", "message": emerging["message"]})
                budget.remaining()
                emerging = {**intersect_context(initial, get_context(root, profile)), "status": "ready"}
            if emerging["status"] == "ready":
                emerging["reporting_coverage"] = reporting_coverage(root)
            response = generate_proposal(
                question, emerging, chat=chat, model=trace["model"], mode=trace["grounding_mode"],
                repair=CORRECTIONS.get(reason),
            )
            trace["selected_objects"] = response["trace"]["selected_objects"]
            if response["status"] == "failure":
                reason = response.get("failure_code", "provider_failure")
                if reason not in CORRECTIONS:
                    trace["phases"].append(reason)
                    return finish({"status": reason, "message": response["message"]})
            elif response["status"] != "proposal":
                return finish({"status": response["status"], "message": response["message"]})
            else:
                proposal = SQLProposal.model_validate({key: value for key, value in response.items() if key != "trace"})
                remaining = budget.remaining()
                expired = Event()
                timer = Timer(remaining, expired.set)
                timer.daemon = True
                timer.start()
                try:
                    execution = execute_proposal(
                        proposal, profile, root=root, cancel_event=expired,
                        limits=QueryLimits(statement_ms=max(1, min(3000, int(remaining * 1000)))),
                    )
                except QueryDenied:
                    trace["phases"].append("denied")
                    return finish({"status": "denied", "message": "The proposal failed the independent SQL policy."})
                except ExecutionError as error:
                    reason = "timeout" if expired.is_set() else error.status
                    if reason != "reference_error":
                        trace["phases"].append(reason)
                        return finish({"status": reason, "message": "The request exceeded its time budget."
                                       if expired.is_set() else str(error)})
                else:
                    trace["phases"].append("success" if execution["rows"] else "empty")
                    trace["catalog_version"] = execution["catalog_version"]
                    try:
                        explanation = summarize_result(execution)
                    except (TypeError, KeyError, ValueError):
                        explanation = None
                        trace["phases"].append("explanation_failure")
                    return finish({**execution, "sql": proposal.sql, "assumptions": proposal.assumptions,
                                   "referenced_objects": proposal.referenced_objects, "explanation": explanation})
                finally:
                    timer.cancel()
        trace["phases"].append(reason)
        return finish({"status": "repair_exhausted", "message": "No valid proposal was found within the repair limit."})
    except BudgetExceeded:
        trace["phases"].append("budget_exhausted")
        return finish({"status": "budget_exhausted", "message": "The provider request or time budget was reached."})
    except IndexNotReady:
        trace["phases"].append("index_unavailable")
        return finish({"status": "index_unavailable", "message": "The current authorized retrieval index is unavailable."})
    except ProviderError:
        trace["phases"].append("provider_failure")
        return finish({"status": "provider_failure", "message": "The configured provider request failed."})
    except (ValueError, OSError, psycopg.Error):
        trace["phases"].append("infrastructure_failure")
        return finish({"status": "infrastructure_failure", "message": "The catalog, database, or provider configuration is unavailable."})
