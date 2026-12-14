"""Resolve source references and execute plans without arbitrary model code."""
from decimal import Decimal, InvalidOperation

from cot_research.experiments.calculations import calculate
from cot_research.experiments.staged.models import CalculationPlan, EvidenceSelection


class StageValidationError(ValueError):
    pass


def annotate_packet(packet: dict) -> tuple[dict, dict[str, dict]]:
    """Give table rows and their period values stable public reference IDs."""
    evidence, facts = [], {}
    for item in packet["evidence"]:
        if "rows" not in item:
            evidence.append(item)
            continue
        periods = item["columns"][1:]
        rows = []
        for index, row in enumerate(item["rows"]):
            row_id = f"{item['id']}:r{index}"
            values = []
            if len(row[1:]) != len(periods):
                raise StageValidationError("Financial table columns do not match its values.")
            for period, raw in zip(periods, row[1:]):
                try:
                    value = Decimal(str(raw))
                except InvalidOperation:
                    raise StageValidationError("A source financial value is not numeric.") from None
                if not value.is_finite():
                    raise StageValidationError("A source financial value is not finite.")
                fact_id = f"{row_id}:{period}"
                facts[fact_id] = {"id": fact_id, "row_id": row_id, "evidence_id": item["id"],
                                  "label": row[0], "period": period, "value": str(value), "unit": packet["unit"]}
                values.append({"id": fact_id, "period": period, "value": str(value)})
            rows.append({"row_id": row_id, "label": row[0], "facts": values})
        evidence.append({"id": item["id"], "rows": rows})
    return {**packet, "evidence": evidence}, facts


def selected_facts(selection: EvidenceSelection, packet: dict, facts: dict[str, dict]) -> dict[str, dict]:
    known_rows = {x["row_id"] for x in facts.values()}
    narratives = {x["id"] for x in packet["evidence"] if "rows" not in x}
    if not set(selection.row_ids) <= known_rows or not set(selection.narrative_ids) <= narratives:
        raise StageValidationError("Evidence selection contains unknown source references.")
    if len(set(selection.row_ids)) != len(selection.row_ids):
        raise StageValidationError("Evidence selection contains duplicate rows.")
    return {key: value for key, value in facts.items() if value["row_id"] in selection.row_ids}


def execute_plan(plan: CalculationPlan, facts: dict[str, dict], required_keys: list[str], limit: int = 40) -> tuple[dict, list[dict]]:
    if len(plan.calculations) > limit:
        raise StageValidationError("Calculation plan exceeds the configured limit.")
    resolved = {key: Decimal(value["value"]) for key, value in facts.items()}
    outputs, trace = {}, []
    for calculation in plan.calculations:
        if calculation.key in resolved:
            raise StageValidationError("Calculation keys must be unique.")
        if any(reference not in resolved for reference in calculation.operands):
            raise StageValidationError("Unknown or forward calculation reference; no literal values are accepted.")
        values = [resolved[reference] for reference in calculation.operands]
        if calculation.operation == "max_abs":
            result = max(values, key=abs)
        else:
            if len(values) > 40:
                raise StageValidationError("Arithmetic tool accepts at most 40 operands.")
            result = Decimal(calculate({"operation": calculation.operation, "values": [str(v) for v in values]}))
        if not result.is_finite():
            raise StageValidationError("Calculated result is not finite.")
        resolved[calculation.key] = result
        outputs[calculation.key] = str(result)
        trace.append({"key": calculation.key, "operation": calculation.operation,
                      "operands": calculation.operands, "resolved_values": [str(v) for v in values], "result": str(result)})
    if not set(required_keys) <= outputs.keys():
        raise StageValidationError("Calculation plan does not produce all requested numeric keys.")
    return {key: outputs[key] for key in required_keys}, trace
