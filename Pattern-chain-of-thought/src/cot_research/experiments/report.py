"""Local results with paired, company-clustered descriptive comparisons."""
import csv
import json
import random
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean

from cot_research.config import experiment_config
from cot_research.experiments.prompts import experiment_conditions
from cot_research.storage import now, read_json, write_json


def paired_comparison(records: list[dict], left: str, right: str) -> dict:
    groups = defaultdict(dict)
    for record in records:
        e = record["evaluation"]
        if e["numerical_eligible"] and record["status"] not in {"budget_stopped", "started"}:
            groups[(e["ticker"], e["question_id"], e["repetition"])][e["condition"]] = int(e["numerical_pass"])
    companies = defaultdict(list)
    for (ticker, _, _), values in groups.items():
        if left in values and right in values:
            companies[ticker].append(values[left] - values[right])
    differences = {ticker: mean(values) for ticker, values in companies.items()}
    if not differences:
        return {"contrast": f"{left}-{right}", "companies": 0, "paired_runs": 0, "difference": None, "interval": None}
    rng = random.Random(20261206)
    values = list(differences.values())
    samples = sorted(mean(rng.choices(values, k=len(values))) for _ in range(2000))
    return {"contrast": f"{left}-{right}", "companies": len(values),
            "paired_runs": sum(len(x) for x in companies.values()), "difference": mean(values),
            "interval": [samples[49], samples[1949]], "per_company": differences,
            "interpretation": "Descriptive 95% percentile company bootstrap; small purposive sample"}


def report(root: Path) -> dict:
    config = experiment_config(root)
    folder = root / "results" / config["experiment_id"]
    folder.mkdir(parents=True, exist_ok=True)
    records = [read_json(p) for p in sorted(folder.glob("*.json")) if p.name != "summary.json"]
    records = [r for r in records if "run_id" in r]
    questions = read_json(root / "data/benchmark/questions.json")
    staged = config.get("workflow") == "staged"
    scheduled = len(questions) * len(experiment_conditions(config)) * config["repetitions"]
    completed = sum(r["status"] == "completed" for r in records)
    ledger = read_json(root / "results/budget.json") if (root / "results/budget.json").exists() else {"requests": []}
    charged = sum((Decimal(x["charged_usd"]) for x in ledger["requests"]), Decimal(0))
    models = sorted({c["provider_model"] for r in records for c in r["calls"]})
    groups = defaultdict(list)
    for r in records:
        groups[(r["split"], r["condition"])].append(r)
    rows = []
    for (split, condition), items in sorted(groups.items()):
        eligible = [r for r in items if r["evaluation"]["numerical_eligible"] and r["status"] not in {"budget_stopped", "started"}]
        rows.append({"split": split, "condition": condition, "recorded": len(items),
                     "completed": sum(r["status"] == "completed" for r in items), "numerical_denominator": len(eligible),
                     "numerical_passes": sum(r["evaluation"]["numerical_pass"] for r in eligible),
                     "pass_rate": mean(int(r["evaluation"]["numerical_pass"]) for r in eligible) if eligible else None,
                     "valid_citation_ids": sum(r["evaluation"]["citation_ids_valid"] for r in items),
                     "mean_latency_seconds": mean(r["latency_seconds"] for r in items),
                     "estimated_upper_cost_usd": str(sum((Decimal(r["estimated_upper_cost_usd"]) for r in items), Decimal(0)))})
    test = [r for r in records if r["split"] == "test"]
    comparisons = [] if staged else [paired_comparison(test, "D", "C"), paired_comparison(test, "B", "A")]
    breakdowns = []
    for dimension in ["ticker", "family", "repetition"]:
        segments = defaultdict(list)
        for r in records:
            segments[(r["split"], r["condition"], str(r[dimension]))].append(r)
        for (split, condition, value), items in sorted(segments.items()):
            eligible = [r for r in items if r["evaluation"]["numerical_eligible"] and r["status"] not in {"budget_stopped", "started"}]
            breakdowns.append({"dimension":dimension,"value":value,"split":split,"condition":condition,
                               "records":len(items),"numerical_attempts":len(eligible),
                               "numerical_passes":sum(r["evaluation"]["numerical_pass"] for r in eligible)})
    summary = {"generated_at": now(), "scheduled": scheduled, "recorded": len(records), "completed": completed,
               "workflow": config.get("workflow", "baseline"), "conditions": experiment_conditions(config),
               "not_recorded": scheduled-len(records), "statuses": dict(Counter(r["status"] for r in records)),
               "provider_models": models, "budget_limit_usd": config["authorized_budget_usd"],
               "cumulative_upper_cost_usd": str(charged), "api_requests_including_smoke_and_retries": len(ledger["requests"]),
               "experiment_prompt_tokens": sum(c["prompt_tokens"] or 0 for r in records for c in r["calls"]),
               "experiment_completion_tokens": sum(c["completion_tokens"] or 0 for r in records for c in r["calls"]),
               "experiment_tool_calls": sum(len(r["tool_results"]) for r in records),
               "comparisons": comparisons, "groups": rows,
               "validity": "Exploratory; source cross-checks automated, no expert review; incomplete batches are not full pilot results."}
    write_json(folder / "summary.json", summary)
    with (folder / "scores.csv").open("w", newline="", encoding="utf-8") as stream:
        evaluations = [r["evaluation"] for r in records]
        keys = sorted({k for e in evaluations for k in e})
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for item in evaluations:
            writer.writerow({k: json.dumps(v) if isinstance(v, dict) else v for k, v in item.items()})
    with (folder / "groups.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["split", "condition"])
        writer.writeheader()
        writer.writerows(rows)
    with (folder / "breakdowns.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(breakdowns[0]) if breakdowns else ["dimension"])
        writer.writeheader()
        writer.writerows(breakdowns)
    lines = ["# Financial Reasoning Pilot Results", "", f"Generated: {summary['generated_at']}", "",
             f"Recorded {len(records)}/{scheduled} planned runs; {completed} completed with valid answer schemas.",
             f"Cumulative conservative model-cost estimate: US${charged:.6f} of the US${config['authorized_budget_usd']} authorization. Includes smoke tests, uncertain reservations, and retries.",
             "This estimate uses the configured conservative provider rates and is not provider-reconciled billing.", "",
             "## Numerical outcomes", "", "| Split | Condition | Passes / numerical attempts | Pass rate |",
             "| --- | --- | --- | --- |"]
    for row in rows:
        rate = f"{row['pass_rate']:.1%}" if row['pass_rate'] is not None else "n/a"
        lines.append(f"| {row['split']} | {row['condition']} | {row['numerical_passes']} / {row['numerical_denominator']} | {rate} |")
    method_description = ("S: four-stage evidence selection, Python calculation execution, model verification, and final answer. This is a separate workflow, not an A-D factorial comparison."
                          if staged else "A: direct; B: checklist; C: calculation tools; D: checklist plus tools. All conditions use identical evidence packets and output contracts.")
    lines += ["", method_description,
              "Numerical failures include invalid model answers and API errors; budget-stopped records are separate and excluded from numerical-attempt denominators.",
              "", "## Held-out paired comparisons", ""]
    for c in comparisons:
        if c["difference"] is None:
            lines.append(f"- {c['contrast']}: no paired numerical results available.")
        else:
            lo, hi = c["interval"]
            lines.append(f"- {c['contrast']}: {c['difference']:+.1%} pass-rate difference across {c['companies']} companies and {c['paired_runs']} matched repetitions; descriptive cluster-bootstrap interval [{lo:+.1%}, {hi:+.1%}].")
    lines += ["", "## Limits and interpretation", "",
              ("All planned runs are recorded. " if len(records) == scheduled else "The planned matrix is incomplete. ") +
              ("Different provider model identifiers were observed; pooled comparisons need separate review." if len(models) > 1 else
               "The paired comparisons describe this benchmark only and do not establish general reasoning improvements."),
              "This purposive large-company pilot has only six held-out companies. Repetitions are not independent companies; intervals are descriptive.",
              "References were automatically cross-checked against source iXBRL and exact-accession SEC facts. P&G has a reported-table rounding residual of -1 million in each period; it is preserved in the reference, not forced to zero. No qualified financial review was supplied.",
              "Citation metrics check evidence-ID validity and presence, not independent semantic support. Interpretations, uncertainty quality, and unsupported-claim judgments remain provisional and are not headline scores.",
              "Historical filings may be in model training data. A model-identifier change or incomplete batch prevents a full frozen-pilot claim.",
              f"Observed provider model identifiers: {', '.join(models) or 'none'}.", "",
              "## Representative records", ""]
    for desired in [True, False]:
        r = next((r for r in test if r["evaluation"]["numerical_eligible"] and r["evaluation"]["numerical_pass"] == desired), None)
        if r:
            lines.append(f"- [{r['run_id']}]({r['run_id']}.json): {r['status']}; numerical pass={r['evaluation']['numerical_pass']}.")
    if staged:
        from cot_research.experiments.staged.trace_writer import write_trace
        lines += ["", "## Staged audit trails", "",
                  "Each trace records public evidence selections, referenced calculation operands, Python results, model checks, and application validation. Verification is not independent expert review. Partial development runs do not establish effectiveness.", ""]
        for r in records:
            write_trace(folder, r)
            lines.append(f"- [{r['run_id']}](traces/{r['run_id']}.md): {r['status']}.")
    freeze_reference = "../../data/benchmark/freeze.json" if config["experiment_id"] == "pilot-2025-v1" and not (folder / "freeze.json").exists() else "freeze.json"
    lines += ["", "## Reproduce and inspect", "", f"See `summary.json`, `scores.csv`, `groups.csv`, `breakdowns.csv`, per-run JSON manifests, `../budget.json`, and `{freeze_reference}`. Do not modify frozen inputs to tune against test failures.", ""]
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return summary
