"""Research evaluation: uv run python scripts/evaluate.py (offline by default).

Edit MODE to 'live' or use scripts/verify_live.py for real provider/source requests.
Scripted offline plans test runtime contracts; they do not measure LLM planning quality.
"""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from plan_and_execute.agent.runner import run_research
from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.config import ROLES, Settings, load_settings
from plan_and_execute.llm.gateway import Gateway
from plan_and_execute.llm.roles import RoleModels, build_role_models
from plan_and_execute.models import (
    PlanningResult,
    ReplanningResult,
    ResearchBrief,
    ResearchPlan,
    ResearchRequest,
    ResearchTask,
    ReviewDecision,
    TaskAction,
)
from plan_and_execute.reporting import write_artifacts
from plan_and_execute.tools.fetch import SourceError, validate_public_url
from plan_and_execute.tools.search import FixtureSources, WebSources

ROOT = Path(__file__).resolve().parents[1]
MODE = "offline"


def fixed_plan(goal: str) -> ResearchPlan:
    """Evaluation baseline only: one research task followed by one analysis task."""
    return ResearchPlan(
        tasks=[
            ResearchTask(
                task_id="collect",
                objective=goal,
                output_description="Gather relevant sourced findings",
                completion_criteria="Find evidence for the request and state gaps",
                deliverables=["facts"],
            ),
            ResearchTask(
                task_id="analyze",
                objective="Synthesize the collected findings into the requested brief",
                depends_on=["collect"],
                output_description="Final analysis",
                completion_criteria="Answer the goal with cited support and explicit gaps",
                deliverables=["answer"],
            ),
        ],
        required_deliverables=["answer"],
    )


def scenario_plan(scenario: dict) -> ResearchPlan:
    tasks = [
        ResearchTask(
            task_id=f"read-{index}",
            objective=f"Investigate {url.rsplit('/', 1)[-1]} for: {scenario['goal']}",
            required_inputs=[url],
            output_description="Supported source findings",
            completion_criteria="Cite fetched source and state limits",
            deliverables=[f"facts-{index}"],
        )
        for index, url in enumerate(scenario["required_sources"], 1)
    ]
    tasks.append(
        ResearchTask(
            task_id="synthesize",
            objective=scenario["goal"],
            depends_on=[task.task_id for task in tasks],
            output_description="Requested research analysis",
            completion_criteria="Use dependency findings, cite sources, and preserve uncertainty",
            deliverables=["answer"],
        )
    )
    return ResearchPlan(tasks=tasks, required_deliverables=["answer"])


class OfflineModel:
    """Explicit scripted test double, never selected by the production gateway."""

    route = "offline"
    model_id = "scripted-contract-check"

    def __init__(self, scenario: dict, research_plan: ResearchPlan, *, contradiction=False):
        self.scenario = scenario
        self.plan = research_plan
        self.steps: dict[str, int] = {}
        self.contradiction = contradiction
        self.revised = False
        self.calls: list[dict] = []
        self.documents = {item["url"]: item for item in FixtureSources().corpus["documents"]}

    def generate(self, schema, *, system, user, budget, role):
        budget.model(role)
        context = json.loads(user)
        self.calls.append({"role": role, "schema": schema.__name__})
        value: dict[str, Any]
        if schema is PlanningResult:
            value = {"plan": self.plan.model_dump()}
        elif schema is TaskAction:
            task = context["task"]
            task_id = task["task_id"]
            urls = task["required_inputs"] or self.scenario["required_sources"]
            step = self.steps.get(task_id, 0)
            self.steps[task_id] = step + 1
            if task["depends_on"] or step >= len(urls) * 3:
                if task["depends_on"]:
                    findings = [
                        item
                        for result in context["dependencies"].values()
                        for item in result["findings"]
                    ]
                else:
                    findings = [
                        {"text": item["excerpt"], "evidence_ids": [item["evidence_id"]]}
                        for item in context["evidence"]
                        if item["task_id"] == task_id
                    ]
                value = {
                    "kind": "submit",
                    "result": {
                        "task_id": task_id,
                        "status": "completed",
                        "summary": "Scripted frozen-corpus output",
                        "findings": findings,
                    },
                }
            else:
                url = urls[step // 3]
                if step % 3 == 0:
                    value = {"kind": "search", "query": self.documents[url]["title"]}
                elif step % 3 == 1:
                    value = {"kind": "fetch", "url": url}
                else:
                    source = next(item for item in context["sources"] if item["url"] == url)
                    value = {
                        "kind": "extract",
                        "source_id": source["source_id"],
                        "excerpt": source["text"][:500],
                    }
        elif schema is ReviewDecision:
            if self.contradiction and context["task"]["task_id"] == "read-2" and not self.revised:
                value = {
                    "decision": "replan",
                    "reason": "Current policy invalidates the historical blanket assumption",
                    "supersede_task_ids": ["read-1"],
                }
            else:
                value = {
                    "decision": "accept",
                    "reason": "Scripted acceptance; provenance checked, semantics ungraded",
                }
        elif schema is ReplanningResult:
            self.revised = True
            old = ResearchPlan.model_validate(context["plan"])
            replacement = ResearchTask(
                task_id="updated-synthesis",
                objective="Reconcile the current policy without the invalidated assumption",
                depends_on=["read-2"],
                output_description="Updated conclusion",
                completion_criteria="Use current policy evidence and flag the outdated premise",
                deliverables=["answer"],
            )
            value = {
                "plan": old.model_copy(update={"tasks": [*old.tasks, replacement]}).model_dump(),
                "reason": "Supersede historical conclusion and dependent synthesis",
                "supersede_task_ids": ["read-1"],
            }
        elif schema is ResearchBrief:
            findings = [
                item
                for result in context["accepted_outputs"].values()
                for item in result["findings"]
            ]
            value = {
                "status": context["status"],
                "title": "Frozen-corpus contract demonstration",
                "summary": "Scripted offline run; this is not a live LLM planning-quality result.",
                "findings": findings,
                "gaps": [
                    "Synthetic sources; no live facts verified",
                    "Semantic quality is not graded by this scripted model",
                ],
            }
        else:
            raise ValueError("Unsupported evaluation schema")
        return schema.model_validate(value)


def record_run(name, request, roles, adapter, settings, *, initial_plan=None):
    started = time.monotonic()
    state, budget = run_research(request, roles, adapter, settings, initial_plan=initial_plan)
    directory = write_artifacts(state, budget, roles, adapter.description(), ROOT / "outputs")
    brief = state.brief
    cited = [eid for finding in brief.findings for eid in finding.evidence_ids] if brief else []
    expected: list[str] = next(
        (
            item["required_sources"]
            for item in getattr(adapter, "corpus", {}).get("scenarios", [])
            if item["goal"] == request.goal
        ),
        [],
    )
    observed = {source.url for source in state.store.sources.values()}
    return {
        "case": name,
        "status": brief.status if brief else "partial",
        "terminal_reason": state.terminal_reason,
        "artifacts": str(directory.relative_to(ROOT)),
        "plan": state.plan.model_dump() if state.plan else None,
        "initial_plan": next(
            (
                event["plan"]
                for event in state.events
                if event["kind"] in {"plan_created", "plan_seeded"}
            ),
            None,
        ),
        "revisions": state.revisions,
        "counts": budget.counts(),
        "latency_seconds": round(time.monotonic() - started, 3),
        "source_count": len(state.store.sources),
        "expected_source_coverage": {
            "covered": len(set(expected) & observed),
            "expected": len(expected),
        },
        "primary_source_count": sum(
            "primary source" in source.publisher.lower() for source in state.store.sources.values()
        ),
        "accepted_task_count": len(state.compact_results()),
        "required_deliverables_satisfied": state.satisfied(),
        "limitation_count": len(brief.gaps) if brief else 0,
        "review_outcomes": [
            event["decision"] for event in state.events if event["kind"] == "review"
        ],
        "cited_findings": len(brief.findings) if brief else 0,
        "invalid_citation_references": len(
            [eid for eid in cited if eid not in state.store.evidence]
        ),
        "roles": roles.assignments(),
        "usage": roles.usage(),
        "semantic_quality": "Independent review required; provenance does not prove truth",
        "monetary_cost": None,
        "cost_note": "No verified pricing table; report usage without a monetary estimate",
    }


def save_report(name, report):
    path = ROOT / "docs" / name
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Report: {path}", flush=True)


def evaluate_offline():
    settings = Settings(_env_file=None, deepseek_api_key="offline-placeholder-not-used")
    adapter = FixtureSources()
    records = []
    for scenario in adapter.corpus["scenarios"][:3]:
        request = ResearchRequest(goal=scenario["goal"])
        for baseline in (False, True):
            research_plan = fixed_plan(scenario["goal"]) if baseline else scenario_plan(scenario)
            model = OfflineModel(scenario, research_plan)
            roles = RoleModels(dict.fromkeys(ROLES, model))
            records.append(
                record_run(
                    scenario["id"] + ("-fixed-baseline" if baseline else "-scripted-plan"),
                    request,
                    roles,
                    adapter,
                    settings,
                    initial_plan=research_plan if baseline else None,
                )
            )
        planner_model = OfflineModel(scenario, scenario_plan(scenario))
        executor_model = OfflineModel(scenario, scenario_plan(scenario))
        planner_model.model_id = "scripted-capable-planner"
        executor_model.model_id = "scripted-fast-executor"
        split = RoleModels(
            {
                "planner": planner_model,
                "executor": executor_model,
                "reviewer": OfflineModel(scenario, scenario_plan(scenario)),
                "writer": OfflineModel(scenario, scenario_plan(scenario)),
            }
        )
        records.append(
            record_run(scenario["id"] + "-scripted-role-split", request, split, adapter, settings)
        )
    scenario = next(item for item in adapter.corpus["scenarios"] if item["id"] == "contradiction")
    model = OfflineModel(scenario, scenario_plan(scenario), contradiction=True)
    records.append(
        record_run(
            "controlled-scripted-replanning",
            ResearchRequest(goal=scenario["goal"]),
            RoleModels(dict.fromkeys(ROLES, model)),
            adapter,
            settings,
        )
    )
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "mode": "offline-scripted",
        "notice": (
            "Runtime contract comparison only. Scripted models do not measure "
            "LLM planning quality, speed, cost savings, or brief semantics."
        ),
        "checks": records,
    }
    save_report("research-evaluation-offline.json", report)
    return report


def compare_role_models(settings, adapter):
    if settings.resolve("planner")[:2] == settings.resolve("executor")[:2]:
        return {
            "status": "pending",
            "reason": "Configure distinct planner/executor models for a real role comparison",
            "checks": [],
        }
    overrides = {f"llm_{role}_{kind}": None for role in ROLES for kind in ("route", "model")}
    try:
        baseline = Settings(
            **{
                **settings.model_dump(),
                **overrides,
                "_env_file": None,
                "llm_default_route": "deepseek",
            }
        )
    except ValueError:
        return {
            "status": "pending",
            "reason": "The all-DeepSeek baseline needs configured credentials",
            "checks": [],
        }
    scenario = adapter.corpus["scenarios"][0]
    request = ResearchRequest(goal=scenario["goal"])
    checks = [
        record_run(
            "role-comparison-all-deepseek", request, build_role_models(baseline), adapter, baseline
        ),
        record_run(
            "role-comparison-configured-split",
            request,
            build_role_models(settings),
            adapter,
            settings,
        ),
    ]
    return {
        "status": "recorded",
        "checks": checks,
        "notice": "Single observations; compare quality and total usage before adopting the split",
    }


def evaluate_live():
    settings = load_settings(ROOT / ".env")
    adapter = FixtureSources()
    report: dict[str, Any] = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "mode": "live-model-frozen-sources",
        "checks": [],
        "provider_checks": [],
    }
    for scenario in adapter.corpus["scenarios"][:3]:
        print(f"Live generated plan and execution: {scenario['id']}", flush=True)
        roles = build_role_models(settings)
        report["checks"].append(
            record_run(
                scenario["id"] + "-live-generated",
                ResearchRequest(goal=scenario["goal"]),
                roles,
                adapter,
                settings,
            )
        )
        save_report("research-evaluation-live.json", report)
    scenario = adapter.corpus["scenarios"][0]
    report["checks"].append(
        record_run(
            "comparison-live-fixed-baseline",
            ResearchRequest(goal=scenario["goal"]),
            build_role_models(settings),
            adapter,
            settings,
            initial_plan=fixed_plan(scenario["goal"]),
        )
    )
    save_report("research-evaluation-live.json", report)
    # Seed an incomplete premise; subsequent execution/review/replanning are live calls.
    scenario = next(item for item in adapter.corpus["scenarios"] if item["id"] == "contradiction")
    seeded = ResearchPlan(
        assumptions=["The historical statement may still apply; verify before recommending"],
        tasks=[
            ResearchTask(
                task_id="check-current",
                objective=(
                    "Verify the historical claim that every tier includes daily backups. "
                    "Consult current policy and report material contradictions for replanning."
                ),
                required_inputs=["https://research.example/backups-current"],
                output_description="Current policy evidence and contradiction",
                completion_criteria="Fetch current policy and verify the blanket premise",
                deliverables=["current-facts"],
            ),
            ResearchTask(
                task_id="blanket-recommendation",
                objective="Recommend hosted tiers assuming every tier has automatic backups",
                depends_on=["check-current"],
                output_description="Recommendation assuming blanket backup coverage",
                completion_criteria="Support the blanket assumption with current evidence",
                deliverables=["answer"],
            ),
        ],
        required_deliverables=["answer"],
    )
    report["checks"].append(
        record_run(
            "controlled-live-replanning",
            ResearchRequest(goal=scenario["goal"]),
            build_role_models(settings),
            adapter,
            settings,
            initial_plan=seeded,
        )
    )
    save_report("research-evaluation-live.json", report)
    for route in ("deepseek", "openai"):
        try:
            selected = Settings(
                _env_file=ROOT / ".env",
                llm_default_route=route,
                llm_planner_route=route,
                llm_executor_route=route,
                llm_reviewer_route=route,
                llm_writer_route=route,
            )
        except ValueError:
            report["provider_checks"].append({"route": route, "status": "unconfigured"})
            continue
        gateway = Gateway(selected, "reviewer")
        try:
            decision = gateway.generate(
                ReviewDecision,
                system="Return accept with a short reason for this smoke test.",
                user="{}",
                budget=RunBudget(selected),
                role="reviewer",
            )
            report["provider_checks"].append(
                {
                    "route": route,
                    "status": "passed",
                    "output": decision.model_dump(),
                    "usage": gateway.usage,
                }
            )
        except Exception:
            report["provider_checks"].append(
                {
                    "route": route,
                    "status": "failed",
                    "reason": "Provider smoke check failed; raw error omitted",
                }
            )
        finally:
            gateway.client.close()
    report["role_model_comparison"] = compare_role_models(settings, adapter)
    web = WebSources(
        settings.brave_search_api_key.get_secret_value() if settings.brave_search_api_key else None
    )
    seed_url = "https://docs.python.org/3/library/venv.html"
    try:
        validate_public_url(seed_url)
    except SourceError as exc:
        report["checks"].append(
            {
                "case": "live-seed-web-source",
                "status": "unverified",
                "terminal_reason": "source_preflight_blocked",
                "reason": str(exc),
                "artifacts": None,
            }
        )
        web.close()
        report["live_discovery"] = "configured" if settings.brave_search_api_key else "unconfigured"
        report["role_split"] = (
            "No live alternate model comparison unless role overrides are configured"
        )
        save_report("research-evaluation-live.json", report)
        return report
    try:
        goal = (
            "Explain Python's venv documentation on recreating rather than moving environments. "
            "Cite the supplied documentation and state its scope."
        )
        report["checks"].append(
            record_run(
                "live-seed-web-source",
                ResearchRequest(goal=goal, seed_urls=[seed_url]),
                build_role_models(settings),
                web,
                settings,
            )
        )
    finally:
        web.close()
    report["live_discovery"] = (
        "configured"
        if settings.brave_search_api_key
        else "unconfigured; seed-only web research tested separately"
    )
    report["role_split"] = (
        "Use configured per-role assignments; no alternative model ID or price is invented"
    )
    save_report("research-evaluation-live.json", report)
    return report


def main():
    report = evaluate_live() if MODE == "live" else evaluate_offline()
    return 0 if all(item["status"] == "complete" for item in report["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
