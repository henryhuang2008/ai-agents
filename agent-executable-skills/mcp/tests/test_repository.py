"""Evidence retrieval behavior, dataset integrity and snapshot boundaries."""

import copy
import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from business_data_mcp.repository import EvidenceRepository, RepositoryLoadError

DEMO_ROOT = Path(__file__).resolve().parents[1] / "data/demo"


@pytest.fixture
def data_root(tmp_path):
    target = tmp_path / "data"
    shutil.copytree(DEMO_ROOT, target)
    return target


def edit(root, name, change):
    path = root / name
    value = json.loads(path.read_text(encoding="utf-8"))
    change(value)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_different_invoice_ids_retrieve_different_evidence():
    repo = EvidenceRepository(DEMO_ROOT)
    first = repo.get_invoice_review_evidence("DEMO-CO", "INV-1042", "SUP-018")
    second = repo.get_invoice_review_evidence("DEMO-CO", "INV-2005")
    assert first.lookup_status == second.lookup_status == "found"
    assert (first.evidence.invoice_id, first.evidence.quantity) == ("INV-1042", 100)
    assert (second.evidence.invoice_id, second.evidence.quantity) == ("INV-2005", 80)
    assert first.evidence_ref != second.evidence_ref
    assert first.default_review_on == date(2026, 12, 9)
    assert first.retrieved_at.tzinfo is not None
    assert first.evidence.retrieved_at.date() == date(2026, 12, 9)


@pytest.mark.parametrize("method,identifier", [
    ("get_invoice_review_evidence", "INV-DOES-NOT-EXIST"),
    ("get_supplier_application", "APP-DOES-NOT-EXIST"),
    ("get_purchase_request", "PR-DOES-NOT-EXIST"),
])
def test_not_found_never_returns_another_record(method, identifier):
    result = getattr(EvidenceRepository(DEMO_ROOT), method)("DEMO-CO", identifier)
    assert result.lookup_status == "not_found"
    assert result.requested_identity.record_id == identifier
    assert "evidence" not in result.model_dump()


def test_ambiguous_invoice_needs_supplier_and_stays_in_company():
    repo = EvidenceRepository(DEMO_ROOT)
    result = repo.get_invoice_review_evidence("DEMO-CO", "INV-1042")
    assert result.lookup_status == "ambiguous"
    assert {item.supplier_id for item in result.candidates} == {"SUP-018", "SUP-019"}
    assert {item.company_id for item in result.candidates} == {"DEMO-CO"}
    resolved = repo.get_invoice_review_evidence("DEMO-CO", "INV-1042", "SUP-019")
    assert resolved.lookup_status == "found"
    assert resolved.evidence.received_quantity == 100
    assert repo.get_invoice_review_evidence("DEMO-CO", "INV-1042", "SUP-WRONG").lookup_status == "not_found"


def test_company_and_normalized_identifiers_are_respected():
    repo = EvidenceRepository(DEMO_ROOT)
    result = repo.get_invoice_review_evidence(" demo-other ", " inv-1042 ", " sup-018 ")
    assert result.lookup_status == "found"
    assert result.identity.company_id == "DEMO-OTHER"
    assert result.evidence.quantity == 50
    assert repo.get_supplier_application("DEMO-OTHER", "APP-2001").lookup_status == "not_found"
    assert repo.get_purchase_request("DEMO-OTHER", "PR-3001").lookup_status == "not_found"
    assert repo.list_invoices("NO-SUCH-COMPANY").total == 0


def test_applications_and_purchases_have_unique_case_records():
    repo = EvidenceRepository(DEMO_ROOT)
    assert repo.get_supplier_application("DEMO-CO", "APP-2001").evidence.tax_document_status == "present"
    assert repo.get_supplier_application("DEMO-CO", "APP-2002").evidence.tax_document_status == "missing"
    assert repo.get_purchase_request("DEMO-CO", "PR-3001").evidence.requested_total == "2500.00"
    assert repo.get_purchase_request("DEMO-CO", "PR-3002").evidence.requested_total == "12500.00"


@pytest.mark.parametrize("skill,prefix,start,method,changed_fields", [
    ("review-supplier-onboarding", "APP", 2001, "get_supplier_application", {"application_id", "legal_name", "registration_id", "source_refs"}),
    ("review-purchase-request", "PR", 3001, "get_purchase_request", {"request_id", "source_refs"}),
])
def test_all_fixture_variants_preserve_evidence_without_answer_payloads(skill, prefix, start, method, changed_fields):
    fixture = Path(__file__).resolve().parents[2] / "skills" / skill / "examples/cases.json"
    cases = json.loads(fixture.read_text(encoding="utf-8"))
    repo = EvidenceRepository(DEMO_ROOT)
    for offset, case in enumerate(cases["cases"]):
        original = {**cases["base_input"], **case["input_overrides"]}
        record_id = f"{prefix}-{start + offset}"
        result = getattr(repo, method)("DEMO-CO", record_id)
        actual = result.evidence.model_dump(mode="json")
        assert {key: value for key, value in actual.items() if key not in changed_fields} == {
            key: value for key, value in original.items() if key not in changed_fields
        }
        assert all(record_id in reference and "DEMO-CO" in reference for reference in actual["source_refs"].values())


def test_valid_unsupported_business_scope_is_left_for_policy_review(data_root):
    edit(data_root, "invoices.json", lambda value: value["records"][1]["evidence"].update(currency="EUR"))
    result = EvidenceRepository(data_root).get_invoice_review_evidence("DEMO-CO", "INV-2005")
    assert result.lookup_status == "found"
    assert result.evidence.currency == "EUR"
    assert "status" not in result.model_dump()


@pytest.mark.parametrize("updates", [
    {"screening_status": "clear", "screening_checked_on": None},
    {"review_on": "2026-02-30"},
])
def test_invalid_dates_and_known_screening_without_date_are_storage_errors(data_root, updates):
    edit(data_root, "supplier_applications.json", lambda value: value["records"][0]["evidence"].update(updates))
    with pytest.raises(RepositoryLoadError, match="supplier_applications.json"):
        EvidenceRepository(data_root)


def test_pagination_has_stable_nonoverlapping_pages_and_supplier_filter():
    repo = EvidenceRepository(DEMO_ROOT)
    page = repo.list_invoices("DEMO-CO", limit=2)
    identities = []
    while True:
        identities.extend((item.record_id, item.supplier_id) for item in page.items)
        assert page.total == 5
        assert page.listing_scope == "stored_invoice_records_only"
        assert "history_complete" not in page.model_dump()
        if page.next_offset is None:
            break
        page = repo.list_invoices("DEMO-CO", offset=page.next_offset, limit=2)
    assert len(identities) == len(set(identities)) == 5
    assert identities == sorted(identities)
    assert repo.list_invoices("DEMO-CO", "SUP-018").total == 4
    exhausted = repo.list_invoices("DEMO-CO", offset=100)
    assert exhausted.items == [] and exhausted.next_offset is None


@pytest.mark.parametrize("arguments", [
    {"offset": -1}, {"offset": True}, {"limit": 0}, {"limit": 101}, {"limit": "2"},
])
def test_invalid_pagination_is_not_silently_coerced(arguments):
    with pytest.raises(ValueError, match="Pagination"):
        EvidenceRepository(DEMO_ROOT).list_invoices("DEMO-CO", **arguments)


def test_snapshot_is_detached_and_references_bind_evidence(data_root):
    repo = EvidenceRepository(data_root)
    first = repo.get_invoice_review_evidence("DEMO-CO", "INV-2005")
    original_ref = first.evidence_ref
    first.evidence.prior_invoice_ids.append("INJECTED")
    second = repo.get_invoice_review_evidence("DEMO-CO", "INV-2005")
    assert second.evidence.prior_invoice_ids == []
    assert second.evidence_ref == original_ref
    edit(data_root, "invoices.json", lambda value: value["records"][1]["evidence"].update(quantity=79))
    assert repo.get_invoice_review_evidence("DEMO-CO", "INV-2005").evidence.quantity == 80
    reloaded = EvidenceRepository(data_root).get_invoice_review_evidence("DEMO-CO", "INV-2005")
    assert reloaded.evidence.quantity == 79
    assert reloaded.evidence_ref != original_ref


def test_new_identifier_is_available_after_reload_without_code_change(data_root):
    repo = EvidenceRepository(data_root)

    def add(value):
        record = copy.deepcopy(value["records"][1])
        record["record_id"] = record["evidence"]["invoice_id"] = "INV-NEW-9387"
        record["evidence"]["source_refs"]["invoice"] = "demo:new-invoice-source"
        value["records"].append(record)

    edit(data_root, "invoices.json", add)
    assert repo.get_invoice_review_evidence("DEMO-CO", "INV-NEW-9387").lookup_status == "not_found"
    new = EvidenceRepository(data_root).get_invoice_review_evidence("DEMO-CO", "INV-NEW-9387")
    assert new.lookup_status == "found" and new.evidence.quantity == 80


def test_known_unknowns_are_evidence_not_storage_errors(data_root):
    def change_application(value):
        value["records"][0]["evidence"].update(
            registry_match="unknown", screening_status="unknown", screening_checked_on=None,
            bank_verification="unknown", duplicate_search_complete=False,
        )

    edit(data_root, "supplier_applications.json", change_application)
    edit(data_root, "purchase_requests.json", lambda value: value["records"][0]["evidence"].update(
        supplier_status="unknown", budget_complete=False, available_budget="-10.00", total_verified=False,
    ))
    repo = EvidenceRepository(data_root)
    assert repo.get_supplier_application("DEMO-CO", "APP-2001").evidence.screening_checked_on is None
    assert repo.get_purchase_request("DEMO-CO", "PR-3001").evidence.available_budget == "-10.00"
    assert repo.get_invoice_review_evidence("DEMO-CO", "INV-2007").evidence.history_complete is False


@pytest.mark.parametrize("field,value", [
    ("quantity", True), ("received_quantity", None), ("unit_price", "NaN"),
    ("net_amount", 2500.0), ("retrieved_at", "2026-12-09T02:00:00"),
    ("expected", {"status": "hold"}), ("source_refs", {"invoice": "only-one-source"}),
])
def test_invalid_stored_invoice_data_fails_startup(data_root, field, value):
    edit(data_root, "invoices.json", lambda data: data["records"][0]["evidence"].update({field: value}))
    with pytest.raises(RepositoryLoadError, match="invoices.json"):
        EvidenceRepository(data_root)


@pytest.mark.parametrize("name", ["invoices.json", "supplier_applications.json", "purchase_requests.json"])
def test_duplicate_composite_keys_fail_startup(data_root, name):
    def duplicate(value):
        record = copy.deepcopy(value["records"][0])
        record["company_id"] = record["company_id"].lower()
        value["records"].append(record)

    edit(data_root, name, duplicate)
    with pytest.raises(RepositoryLoadError, match="Duplicate composite"):
        EvidenceRepository(data_root)


def test_identity_and_dataset_version_mismatches_fail_startup(data_root):
    edit(data_root, "invoices.json", lambda value: value["records"][0].update(record_id="WRONG-ID"))
    with pytest.raises(RepositoryLoadError, match="invoices.json"):
        EvidenceRepository(data_root)
    edit(data_root, "invoices.json", lambda value: value["records"][0].update(record_id="INV-1042"))
    edit(data_root, "purchase_requests.json", lambda value: value.update(dataset_version="wrong-version"))
    with pytest.raises(RepositoryLoadError, match="dataset version"):
        EvidenceRepository(data_root)


@pytest.mark.parametrize("content", [
    "{invalid-json", '{"dataset_version":"one","dataset_version":"two"}',
    '{"value": NaN}',
])
def test_malformed_or_duplicate_json_members_fail_startup(data_root, content):
    (data_root / "manifest.json").write_text(content, encoding="utf-8")
    with pytest.raises(RepositoryLoadError, match="manifest.json"):
        EvidenceRepository(data_root)


def test_missing_file_and_invalid_root_do_not_look_like_no_match(data_root):
    (data_root / "purchase_requests.json").unlink()
    with pytest.raises(RepositoryLoadError, match="purchase_requests.json"):
        EvidenceRepository(data_root)
    with pytest.raises(RepositoryLoadError, match="data root"):
        EvidenceRepository(data_root / "nonexistent")


def test_pathlike_identifier_is_only_a_lookup_key():
    result = EvidenceRepository(DEMO_ROOT).get_invoice_review_evidence("DEMO-CO", "../../manifest.json")
    assert result.lookup_status == "not_found"


def test_resolved_file_cannot_escape_configured_root(data_root, monkeypatch):
    path = data_root / "invoices.json"
    outside = data_root.parent / "outside-invoices.json"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    try:
        path.symlink_to(outside)
    except OSError:
        # Windows may deny symlink creation. Exercise the same resolved-target
        # boundary with a readable external file rather than skipping the check.
        original_resolve = Path.resolve

        def resolve(candidate, *args, **kwargs):
            return outside if candidate == path else original_resolve(candidate, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(RepositoryLoadError, match="invoices.json"):
        EvidenceRepository(data_root)


def test_errors_do_not_echo_raw_evidence(data_root):
    edit(data_root, "invoices.json", lambda value: value["records"][0]["evidence"].update(unit_price="private-invalid-value"))
    with pytest.raises(RepositoryLoadError) as caught:
        EvidenceRepository(data_root)
    assert "private-invalid-value" not in str(caught.value)
    assert str(data_root) not in str(caught.value)


def test_demo_files_contain_no_test_answer_payloads():
    forbidden = {"expected", "expected_status", "finding_codes", "required_approver_role", "next_owner", "findings", "input_overrides", "base_input"}

    def inspect(value):
        if isinstance(value, dict):
            assert not forbidden.intersection(value)
            for child in value.values():
                inspect(child)
        elif isinstance(value, list):
            for child in value:
                inspect(child)

    for path in DEMO_ROOT.glob("*.json"):
        inspect(json.loads(path.read_text(encoding="utf-8")))
