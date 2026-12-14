"""Construct the benchmark before any held-out model answers are inspected."""
from decimal import Decimal
from pathlib import Path

from cot_research.models import Question
from cot_research.storage import digest, read_json, write_json


def packet(case: dict) -> dict:
    return {"company": case["ticker"], "period": case["period"], "prior_period": case["prior_period"],
            "unit": case["unit"], "evidence": [{"id": case["evidence_id"],
             "columns": ["line", case["period"], case["prior_period"]],
             "rows": [[r["label"], r["values"][case["period"]], r["values"][case["prior_period"]]] for r in case["rows"]]}] + case["notes"]}


def questions(case: dict) -> list[Question]:
    current, prior, rows = case["period"], case["prior_period"], case["rows"]
    ni, ocf = rows[0]["values"], rows[-1]["values"]
    adjustments = {p: sum((Decimal(r["values"][p]) for r in rows[1:-1]), Decimal(0)) for p in [current, prior]}
    largest = max(rows[1:-1], key=lambda r: abs(Decimal(r["values"][current])-Decimal(r["values"][prior])))
    records = [
        ("extraction", "Extract net income and operating cash flow for both annual periods.",
         {"net_income_current": ni[current], "net_income_prior": ni[prior], "ocf_current": ocf[current], "ocf_prior": ocf[prior]}),
        ("reconciliation", "Sum all reported adjustment lines between the opening income line and operating cash flow for each period. Give the total adjustments and the reconciliation residual (operating cash flow minus opening income minus those adjustments) for the current period.",
         {"adjustments_current": adjustments[current], "adjustments_prior": adjustments[prior],
          "residual_current": Decimal(ocf[current])-Decimal(ni[current])-adjustments[current]}),
        ("attribution", "Compute current minus prior changes in operating cash flow, opening income, and the gap between them. Identify the individual adjustment line with the largest absolute change and give its signed change; exclude opening income and the operating-cash-flow total.",
         {"ocf_change": Decimal(ocf[current])-Decimal(ocf[prior]), "income_change": Decimal(ni[current])-Decimal(ni[prior]),
          "gap_change": (Decimal(ocf[current])-Decimal(ni[current]))-(Decimal(ocf[prior])-Decimal(ni[prior])),
          "largest_driver_change": Decimal(largest["values"][current])-Decimal(largest["values"][prior])}),
        ("interpretation", "Does the supplied evidence establish that the cash-flow-versus-income gap is temporary rather than recurring? Distinguish supported statements from uncertainty. Return an empty values object.", {}),
        ("sufficiency", "What additional evidence would help distinguish timing effects from a recurring operating issue? State the limitations of this packet. Return an empty values object.", {}),
    ]
    result = []
    for family, prompt, expected in records:
        if expected:
            prompt += " Return exactly these numeric value keys: " + ", ".join(expected) + "."
        result.append(Question(id=f"{case['ticker']}-{family}", ticker=case["ticker"], split=case["split"],
                               family=family, prompt=prompt, expected=expected, tolerance=Decimal("0.01"),
                               period=current, unit=case["unit"], required_evidence=[case["evidence_id"]]))
    return result


def build_benchmark(root: Path, config: dict) -> dict:
    cohort, records = [], []
    for company in config["companies"]:
        case = read_json(root / "data/processed" / f"{company['ticker']}.json")
        if case["split"] != company["split"]:
            raise ValueError("Company split differs from the recorded configuration.")
        evidence = packet(case)
        write_json(root / "data/benchmark/packets" / f"{company['ticker']}.json", evidence)
        records.extend(q.model_dump(mode="json") for q in questions(case))
        cohort.append({**company, "period": case["period"], "accession": case["filing"]["accession"],
                       "url": case["filing"]["url"], "packet_hash": digest(evidence),
                       "reference_review": case["reference_review"], "bridge_residuals": case["bridge_residuals"]})
    write_json(root / "data/benchmark/questions.json", records)
    write_json(root / "data/benchmark/cohort.json", cohort)
    return {"companies": len(cohort), "questions": len(records), "numerical_questions": sum(bool(q["expected"]) for q in records)}
