"""Run grounding, DeepSeek generation, independent validation, and read-only execution."""

from dataclasses import replace
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from threading import Event, Timer
from time import monotonic
from uuid import uuid4

import psycopg

from execution.runner import ExecutionError, QueryLimits, execute_proposal
from generation.contract import SQLProposal
from generation.deepseek import DeepSeekConfig
from generation.proposal import generate_proposal
from grounding.artifacts import CatalogArtifactError, fingerprint, read_published_catalog
from grounding.live_access import AccessCheckError, authorize_profile
from grounding.retrieval import ground_question
from settings import OnlineSettings
from validation.policy import MetricScopeError, QueryDenied
from .audit import append_audit
from .budget import BudgetExceeded, RecoveryLimits, RequestBudget


CORRECTIONS = {
    "invalid_proposal": "Return a complete structured proposal with valid PostgreSQL syntax and correctly bound parameters. Preserve the metric and filters.",
    "reference_error": "A referenced column or relation was unavailable. Use the supplied authorized identifiers and preserve the original question.",
    "insufficient_context": "Review the expanded authorized context for the original metric and grain. Select the appropriate reporting object. Do not invent a join or change the question.",
    "metric_scope": "Use WHERE order_status = 'delivered' before GROUP BY, and SUM(price) as the item-sales measure. A filtered sum over all statuses creates empty groups and does not match the requested delivered-only cohort.",
}


def summarize_result(result: dict) -> str:
    count = len(result["rows"])
    if result["truncated"]:
        return f"Returned {count} rows, truncated by the configured {result['truncation_reason']} limit."
    if not count:
        return "The query returned no rows for the supplied filters."
    if count == 1 and len(result["columns"]) == 1:
        value = result["rows"][0][0]
        if value is None:
            return f"{result['columns'][0]} is NULL for these filters."
        if len(str(value)) <= 160:
            return f"{result['columns'][0]} is {value}."
    return f"The query returned {count} rows with columns {', '.join(result['columns'])}."


def _live_profile(settings, catalog_dir, version, max_age_seconds, budget):
    published = read_published_catalog(catalog_dir, max_age_seconds=max_age_seconds)
    if published.version != version:
        raise ExecutionError("catalog_stale", "The active catalog changed. Ground the question again.")
    profile = published.catalog["profiles"].get(settings.profile)
    if not profile:
        raise ExecutionError("denied", "The reporting profile is unavailable.")
    return authorize_profile(settings, published, profile, timeout=budget.remaining())


def _generation_context(grounded, initial, current, *, expand=False):
    permitted = {name: obj for name, obj in current["objects"].items() if initial["objects"].get(name) == obj}
    requested = grounded["objects"]
    if not set(requested) <= permitted.keys() or any(permitted[name] != obj for name, obj in requested.items()):
        raise ExecutionError("denied", "The grounded reporting objects changed or lost access.")
    objects = permitted if expand else requested
    allowed_relationships = initial["relationships"] if expand else grounded["relationships"]
    relationships = [edge for edge in current["relationships"] if edge in allowed_relationships
                     and edge["from_object"] in objects and edge["to_object"] in objects]
    selected = {**grounded, "objects": objects, "relationships": relationships,
                "guidance": current["guidance"] if not current["withheld_count"] else []}
    selected.pop("context_fingerprint", None)
    return {**selected, "context_fingerprint": fingerprint(selected)}


def run_query(question: str, settings: OnlineSettings, catalog_dir: Path, *,
              limits=RecoveryLimits(), query_limits=QueryLimits(), top_k=3, max_age_seconds=86400,
              audit_path: Path | None = None, clarification: str | None = None, chat=None) -> dict:
    """Execute the same bounded workflow from main.py or evaluation code."""
    question = question.strip()
    if clarification is not None:
        question = f"{question}\nUser clarification: {clarification.strip()}"
    started = monotonic()
    budget = RequestBudget(started + limits.seconds, limits.provider_requests)
    trace = {"request_id": uuid4().hex, "started_at": datetime.now(timezone.utc).isoformat(),
             "profile": settings.profile, "model": settings.deepseek_model,
             "catalog_version": None, "source_catalog_version": None, "repairs": 0,
             "initial_objects": [], "generation_objects": [], "phases": []}

    def finish(result):
        trace.update(outcome=result["status"], elapsed_ms=round((monotonic() - started) * 1000),
                     provider_requests=budget.requests, chat_requests=budget.chat_requests,
                     embedding_requests=budget.embedding_requests, prompt_tokens=budget.prompt_tokens,
                     completion_tokens=budget.completion_tokens, cached_prompt_tokens=budget.cached_prompt_tokens,
                     chat_usage_responses=budget.chat_usage_responses, embedding_tokens=budget.embedding_tokens,
                     embedding_usage_responses=budget.embedding_usage_responses)
        complete = {**result, "trace": trace}
        if audit_path is not None:
            try:
                append_audit(audit_path, trace, result)
            except OSError:
                complete["audit_warning"] = "The local audit record could not be written."
        return complete

    try:
        grounding = ground_question(question, settings, catalog_dir, top_k=top_k, max_age_seconds=max_age_seconds,
                                    budget=budget, clarified=clarification is not None)
        trace["catalog_version"] = grounding.get("catalog_version")
        trace["phases"].append(f"grounding:{grounding['status']}")
        if grounding["status"] != "ready":
            return finish({"status": grounding["status"], "message": grounding.get("message"),
                           "reason": grounding.get("reason")})

        grounded = grounding["context"]
        trace["source_catalog_version"] = grounded["source_catalog_version"]
        trace["initial_objects"] = sorted(grounded["objects"])
        initial = _live_profile(settings, catalog_dir, grounded["catalog_version"], max_age_seconds, budget)
        config = DeepSeekConfig.from_settings(settings)

        def bounded_chat(messages, **kwargs):
            timeout = budget.reserve(config.timeout, chat=True)
            response = chat(messages, **kwargs) if chat is not None else config.chat_client(timeout).chat(messages, **kwargs)
            budget.record_chat(response)
            return response

        failure = None
        for attempt in range(limits.repairs + 1):
            trace["repairs"] = attempt
            current = initial if attempt == 0 else _live_profile(settings, catalog_dir, grounded["catalog_version"], max_age_seconds, budget)
            context = _generation_context(grounded, initial, current, expand=attempt > 0)
            trace["generation_objects"] = sorted(context["objects"])
            proposal_response = generate_proposal(question, {**context, "status": "ready"}, chat=bounded_chat,
                                                  model=config.model, mode="retrieval", repair=CORRECTIONS.get(failure))
            status = proposal_response["status"]
            trace["phases"].append(f"generation:{status}")
            if status == "failure":
                failure = proposal_response["failure_code"]
                trace["phases"].append(failure)
                if failure in CORRECTIONS:
                    continue
                return finish({"status": failure, "message": proposal_response["message"]})
            if status == "unsupported" and attempt < limits.repairs and set(context["objects"]) < set(initial["objects"]):
                failure = "insufficient_context"
                trace["phases"].append(failure)
                continue
            if status != "proposal":
                return finish({"status": status, "message": proposal_response["message"]})

            proposal = SQLProposal.model_validate({key: value for key, value in proposal_response.items() if key != "trace"})
            remaining = budget.remaining()
            expired = Event()
            timer = Timer(remaining, expired.set)
            timer.daemon = True
            timer.start()
            try:
                execution = execute_proposal(
                    proposal, settings, catalog_dir, context, cancel_event=expired,
                    limits=replace(query_limits, statement_ms=max(1, min(query_limits.statement_ms, int(remaining * 1000)))),
                    max_age_seconds=max_age_seconds, connect_timeout=max(1, min(5, ceil(remaining))), question=question,
                )
            except MetricScopeError:
                failure = "metric_scope"
                trace["phases"].append("validation:metric_scope")
            except QueryDenied:
                trace["phases"].append("validation:denied")
                return finish({"status": "denied", "message": "The proposal was denied by independent SQL validation."})
            except ExecutionError as error:
                failure = "timeout" if expired.is_set() else error.status
                trace["phases"].append(f"execution:{failure}")
                if failure not in CORRECTIONS:
                    return finish({"status": failure, "message": "The request deadline was reached." if expired.is_set() else str(error)})
            else:
                trace["phases"].extend(["validation:allowed", "execution:success"])
                trace["referenced_objects"] = proposal.referenced_objects
                return finish({**execution, "sql": proposal.sql, "assumptions": proposal.assumptions,
                               "explanation": summarize_result(execution)})
            finally:
                timer.cancel()

        return finish({"status": "repair_exhausted", "message": "No executable proposal was found within the configured repair budget."})
    except BudgetExceeded as exc:
        return finish({"status": "budget_exhausted", "message": str(exc)})
    except ExecutionError as exc:
        return finish({"status": exc.status, "message": str(exc)})
    except CatalogArtifactError:
        return finish({"status": "catalog_stale", "message": "Refresh the catalog and indexes before retrying."})
    except AccessCheckError as exc:
        return finish({"status": "access_unavailable", "message": str(exc)})
    except (ValueError, OSError, TypeError, psycopg.Error):
        return finish({"status": "infrastructure_failure", "message": "The database, catalog, or provider configuration is unavailable."})
