"""Deterministic sample policies. No model, network call or business-system write."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
import importlib.util

from pydantic import ValidationError

from business_skill_runner.config import PROJECT_ROOT
from business_skill_runner.policy.schemas import InvoiceInput, OnboardingInput, PurchaseInput


@dataclass(frozen=True)
class Definition:
    name: str
    version: str
    record_type: str
    id_field: str
    evaluator: str
    input_model: type


DEFINITIONS = {
    item.name: item for item in (
        Definition("review-supplier-invoice", "AP-001/1.0", "invoice", "invoice_id", "evaluate_supplier_invoice", InvoiceInput),
        Definition("review-supplier-onboarding", "SUP-001/1.0", "supplier_application", "application_id", "evaluate_supplier_onboarding", OnboardingInput),
        Definition("review-purchase-request", "PUR-001/1.0", "purchase_request", "request_id", "evaluate_purchase_request", PurchaseInput),
    )
}


@lru_cache
def _invoice_checker():
    path = PROJECT_ROOT / "skills/review-supplier-invoice/scripts/review_invoice.py"
    spec = importlib.util.spec_from_file_location("invoice_policy_helper", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.review


def evaluate(skill_name: str, data: dict) -> dict:
    definition = DEFINITIONS[skill_name]
    raw = data if isinstance(data, dict) else {}
    result = {
        "policy_version": definition.version, definition.id_field: raw.get(definition.id_field),
        "status": "needs_info", "findings": [], "next_owner": "procurement",
        "source_refs": raw.get("source_refs", {}) if isinstance(raw.get("source_refs", {}), dict) else {},
    }
    if definition.record_type == "purchase_request":
        result["required_approver_role"] = None
    if definition.record_type == "invoice":
        result["next_owner"] = "ap_analyst"

    def fail(code, detail):
        result["findings"].append({"code": code, "detail": detail})
        return result

    try:
        parsed = definition.input_model.model_validate(data)
        values = parsed.model_dump(mode="json")
    except ValidationError:
        return fail("INVALID_INPUT", "Required policy evidence is missing or invalid.")
    if definition.record_type == "invoice":
        return _invoice_checker()(values)
    if definition.record_type == "supplier_application":
        if values["screening_status"] != "unknown" and values["screening_checked_on"] is None:
            return fail("INVALID_INPUT", "A known screening result requires its check date.")
        if (values["country"], values["currency"], values["supplier_type"], values["request_type"]) != ("US", "USD", "goods", "new_supplier"):
            return fail("UNSUPPORTED_SCOPE", "Use procurement review for this supplier scope.")
    else:
        if Decimal(values["requested_total"]) <= 0:
            return fail("INVALID_INPUT", "The purchase total must be positive.")
        if (values["country"], values["currency"], values["purchase_type"], values["recurring"]) != ("US", "USD", "goods", False):
            return fail("UNSUPPORTED_SCOPE", "Use procurement review for this purchase scope.")

    findings = []

    def add(condition, code, detail, severity, owner):
        if condition:
            findings.append((severity, owner))
            result["findings"].append({"code": code, "detail": detail})

    if definition.record_type == "supplier_application":
        add(values["tax_document_status"] == "missing", "MISSING_TAX_DOCUMENT", "The checklist records a missing tax document.", "needs_info", "procurement")
        add(values["registry_match"] == "unknown", "IDENTITY_UNCONFIRMED", "Registry identity is unconfirmed.", "needs_info", "procurement")
        add(values["registry_match"] == "mismatch", "IDENTITY_MISMATCH", "Registry identity differs from the application.", "hold", "procurement")
        add(not values["duplicate_search_complete"], "INCOMPLETE_DUPLICATE_SEARCH", "Supplier-master search is incomplete.", "needs_info", "supplier_master")
        add(bool(values["candidate_supplier_ids"]), "POTENTIAL_DUPLICATE", "Supplier-master search returned existing candidate IDs.", "hold", "supplier_master")
        screening = values["screening_status"]
        add(screening == "unknown", "SCREENING_REQUIRED", "A screening result is required.", "needs_info", "compliance")
        if screening != "unknown":
            age = (date.fromisoformat(values["review_on"]) - date.fromisoformat(values["screening_checked_on"])).days
            add(not 0 <= age <= 30, "SCREENING_OUTDATED", f"Screening age is {age} days; policy allows 0–30.", "needs_info", "compliance")
        add(screening in {"review", "blocked"}, "SCREENING_EXCEPTION", "Screening requires compliance resolution.", "hold", "compliance")
        add(values["bank_verification"] == "unknown", "BANK_CHECK_REQUIRED", "Finance has not supplied a bank-verification result.", "needs_info", "finance")
        add(values["bank_verification"] == "pending", "BANK_UNVERIFIED", "Finance bank verification is pending.", "hold", "finance")
        owner_order = ["compliance", "finance", "supplier_master", "procurement"]
        clean_owner = "supplier_master_approver"
    else:
        total = Decimal(values["requested_total"])
        role = "line_manager" if total <= 1000 else "department_head" if total <= 10000 else "finance_director"
        result["required_approver_role"] = role if values["total_verified"] else None
        add(not values["business_justification"].strip(), "MISSING_JUSTIFICATION", "The request needs a business justification.", "needs_info", "requester")
        add(not values["total_verified"], "TOTAL_UNVERIFIED", "The all-inclusive total is unverified.", "needs_info", "requester")
        add(values["supplier_status"] == "unknown", "SUPPLIER_UNCONFIRMED", "Supplier eligibility is unknown.", "needs_info", "procurement")
        add(values["supplier_status"] in {"inactive", "blocked"}, "SUPPLIER_INELIGIBLE", "The supplier is inactive or blocked.", "hold", "procurement")
        confirmed = (values["budget_complete"] and not values["budget_includes_request"]
                     and values["budget_department_id"] == values["department_id"]
                     and values["budget_snapshot_period"] == values["budget_period"])
        current = values["budget_as_of"] == values["review_on"]
        add(not confirmed, "BUDGET_UNCONFIRMED", "Budget completeness, department, period or commitment coverage is unconfirmed.", "needs_info", "budget_owner")
        add(not current, "BUDGET_OUTDATED", "The budget snapshot date differs from the review date.", "needs_info", "budget_owner")
        add(values["total_verified"] and confirmed and current and total > Decimal(values["available_budget"]), "BUDGET_EXCEEDED", "The verified total exceeds current available budget.", "hold", "budget_owner")
        owner_order = ["procurement", "budget_owner", "requester"]
        clean_owner = role
    result["status"] = "hold" if any(level == "hold" for level, _ in findings) else "needs_info" if findings else "ready_for_review"
    owners = {owner for level, owner in findings if level == result["status"]}
    result["next_owner"] = next((owner for owner in owner_order if owner in owners), clean_owner)
    return result
