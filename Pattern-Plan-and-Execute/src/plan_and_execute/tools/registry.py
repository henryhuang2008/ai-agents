"""Validated tool dispatch; tool implementations never decide the research plan."""

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.models import TaskAction
from plan_and_execute.tools.evidence import EvidenceStore
from plan_and_execute.tools.fetch import SourceError
from plan_and_execute.tools.search import SourceAdapter


def fetched_result(source, task_id, store, *, cached):
    result = {"source": source.model_dump(), "cached": cached}
    # For short documents the stored body itself is a bounded exact excerpt.
    # The model can cite it immediately rather than spending a call copying text.
    if len(source.text) <= 3000:
        result["evidence"] = store.extract(task_id, source.source_id).model_dump()
    return result


def dispatch(
    action: TaskAction,
    task_id: str,
    adapter: SourceAdapter,
    store: EvidenceStore,
    budget: RunBudget,
) -> dict:
    if action.kind == "search":
        budget.tool()
        candidates = adapter.search(action.query or "", budget)
        store.allowed_urls.update(item.url for item in candidates)
        return {"candidates": [item.model_dump() for item in candidates]}
    if action.kind == "fetch":
        url = action.url or ""
        if url not in store.allowed_urls:
            raise SourceError(
                "Fetch requires a seed, provided catalog URL, or observed search result"
            )
        if url in store.fetched:
            return fetched_result(store.sources[store.fetched[url]], task_id, store, cached=True)
        budget.tool()
        document = adapter.fetch(url, budget)
        return fetched_result(
            store.register(url, document, adapter.mode), task_id, store, cached=False
        )
    if action.kind == "extract":
        return {
            "evidence": store.extract(task_id, action.source_id or "", action.excerpt).model_dump()
        }
    raise SourceError("Submission is a task result, not an external tool")
