"""Run selected real API queries within a shared Bailian request budget."""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass

from httpx import ASGITransport, AsyncClient

from devops_rag.config import Settings
from devops_rag.lib.providers import BailianRequestBudget
from devops_rag.main import create_app
from devops_rag.models.queries import AnswerStatus, QueryRequest, QueryResponse


@dataclass(frozen=True, slots=True)
class LiveCase:
    question: str
    expected_status: AnswerStatus
    expected_sources: tuple[str, ...] = ()


CASES = {
    "oom": LiveCase(
        "How do I diagnose Kubernetes pods OOMKilled after a deployment?",
        "answered",
        ("runbook-oomkilled", "k8s-resource-management"),
    ),
    "crashloop": LiveCase(
        "How do I investigate pods in CrashLoopBackOff?",
        "answered",
        ("runbook-crashloopbackoff", "k8s-pod-lifecycle"),
    ),
    "pending": LiveCase(
        "How do I diagnose Pending pods with FailedScheduling events?",
        "answered",
        ("runbook-pending", "k8s-resource-management"),
    ),
    "imagepull": LiveCase(
        "How do I investigate ImagePullBackOff errors?",
        "answered",
        ("runbook-imagepullbackoff", "k8s-container-images"),
    ),
    "unrelated": LiveCase("How do I bake a chocolate cake?", "insufficient_evidence"),
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test real incident queries via FastAPI."
    )
    parser.add_argument("--case", action="append", choices=CASES, dest="cases")
    parser.add_argument(
        "--max-bailian-requests", type=int, choices=range(1, 6), default=5
    )
    parser.add_argument("--allow-rewrites", action="store_true")
    return parser


def _request(case: LiveCase) -> QueryRequest:
    return QueryRequest(question=case.question, kubernetes_version="1.35")


def _matches(case: LiveCase, response: QueryResponse) -> bool:
    if response.status != case.expected_status:
        return False
    if response.status == "insufficient_evidence":
        return bool(response.follow_up_questions)
    sources = {citation.document_id for citation in response.citations}
    return bool(sources.intersection(case.expected_sources)) and all(
        f"[{citation.id}]" in response.answer for citation in response.citations
    )


def _print_response(response: QueryResponse) -> None:
    print(
        f"Status: {response.status}; retrieval attempts: {response.retrieval_attempts}"
    )
    print(response.answer)
    for citation in response.citations:
        print(f"[{citation.id}] {citation.title} — {citation.source_url}")
    for question in response.follow_up_questions:
        print(f"Follow-up: {question}")


async def _run_case(client: AsyncClient, name: str, timeout: float) -> bool:
    case = CASES[name]
    print(f"\n{name}: {case.question}")
    result = await client.post(
        "/api/v1/queries", json=_request(case).model_dump(), timeout=timeout
    )
    if result.status_code != 200:
        print(f"FAIL HTTP {result.status_code}: {result.text}")
        return False
    response = QueryResponse.model_validate_json(result.content)
    _print_response(response)
    passed = _matches(case, response)
    print("PASS" if passed else "FAIL expected status or citations")
    return passed


async def _run_cases(
    client: AsyncClient, names: list[str], budget: BailianRequestBudget, timeout: float
) -> int:
    health = await client.get("/health", timeout=10)
    if health.status_code != 200:
        print("Qdrant is unavailable. Start it before running live tests.")
        return 1
    for name in names:
        if budget.used >= budget.limit:
            print("Bailian budget exhausted. Remaining cases were skipped.")
            return 1
        if not await _run_case(client, name, timeout):
            return 1
    return 0


async def _run(
    settings: Settings, names: list[str], budget: BailianRequestBudget
) -> int:
    app = create_app(settings, bailian_request_budget=budget)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            return await _run_cases(
                client, names, budget, settings.workflow_timeout_seconds + 5
            )


def main() -> None:
    args = _parser().parse_args()
    settings = Settings() if args.allow_rewrites else Settings(max_query_rewrites=0)
    budget = BailianRequestBudget(args.max_bailian_requests)
    print(f"Bailian request limit: {budget.limit}")
    print(f"Maximum query rewrites: {settings.max_query_rewrites}")
    try:
        exit_code = asyncio.run(_run(settings, args.cases or ["oom"], budget))
    finally:
        print(f"Bailian requests used: {budget.used}/{budget.limit}")
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
