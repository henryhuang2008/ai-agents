"""Read a validated dataset snapshot and resolve business identifiers without an LLM."""

import hashlib
import json
from pathlib import Path

from pydantic import TypeAdapter

from business_data_mcp.schemas import (
    Ambiguous, Collection, Found, Identifier, InvoicePage, InvoiceRecord, Manifest,
    LookupResult, NotFound, OnboardingRecord, PurchaseRecord, RecordIdentity, canonical_id,
)


class RepositoryLoadError(ValueError):
    """Dataset unavailable, corrupt, inconsistent, or outside its configured root."""


def _object_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


def _reject_nonfinite(value):
    raise ValueError("Nonfinite JSON number.")


def _identifier(value) -> str:
    return TypeAdapter(Identifier).validate_python(value)


class EvidenceRepository:
    """Load once at startup. Return detached results; reload by creating a new instance."""

    def __init__(self, data_root: str | Path) -> None:
        try:
            self.data_root = Path(data_root).resolve(strict=True)
            if not self.data_root.is_dir():
                raise ValueError
        except (OSError, ValueError, RuntimeError):
            raise RepositoryLoadError("Configured data root is not an accessible directory.") from None
        self.manifest = self._read("manifest.json", Manifest)
        invoices = self._read("invoices.json", Collection[InvoiceRecord])
        applications = self._read("supplier_applications.json", Collection[OnboardingRecord])
        purchases = self._read("purchase_requests.json", Collection[PurchaseRecord])
        for collection in (invoices, applications, purchases):
            if collection.dataset_version != self.manifest.dataset_version:
                raise RepositoryLoadError("Collection dataset version differs from manifest.")
        self._invoices = self._index(invoices.records, invoice=True)
        self._applications = self._index(applications.records)
        self._purchases = self._index(purchases.records)
        self._by_invoice_number = {}
        for record in self._invoices.values():
            key = (canonical_id(record.company_id), canonical_id(record.record_id))
            self._by_invoice_number.setdefault(key, []).append(record)

    def _read(self, name, schema):
        try:
            path = (self.data_root / name).resolve(strict=True)
            if not path.is_relative_to(self.data_root):
                raise ValueError("File escapes configured root.")
            raw = json.loads(
                path.read_text(encoding="utf-8"),
                object_pairs_hook=_object_without_duplicates, parse_constant=_reject_nonfinite,
            )
            return schema.model_validate(raw)
        except (OSError, ValueError, RuntimeError):
            # Do not echo raw records, sensitive field values, or absolute paths.
            raise RepositoryLoadError(f"Cannot load valid evidence from {name}.") from None

    @staticmethod
    def _index(records, invoice=False):
        index = {}
        for record in records:
            key = (canonical_id(record.company_id), canonical_id(record.record_id))
            if invoice:
                key += (canonical_id(record.evidence.supplier_id),)
            if key in index:
                raise RepositoryLoadError("Duplicate composite business identifier in collection.")
            index[key] = record
        return index

    def _metadata(self):
        return {
            "dataset_version": self.manifest.dataset_version,
            "default_review_on": self.manifest.default_review_on,
        }

    @staticmethod
    def _identity(record):
        return RecordIdentity(
            company_id=record.company_id, record_type=record.record_type,
            record_id=record.record_id, supplier_id=getattr(record.evidence, "supplier_id", None),
        )

    def _found(self, record) -> Found:
        snapshot = {"dataset_version": self.manifest.dataset_version, "record": record.model_dump(mode="json")}
        digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return Found(
            **self._metadata(), identity=self._identity(record),
            evidence_ref=f"evidence:sha256:{digest}", evidence_version=record.evidence_version,
            evidence=record.evidence.model_copy(deep=True),
        )

    def get_invoice_review_evidence(self, company_id: str, invoice_id: str, supplier_id: str | None = None) -> LookupResult:
        company_id, invoice_id = _identifier(company_id), _identifier(invoice_id)
        supplier_id = _identifier(supplier_id) if supplier_id is not None else None
        requested = RecordIdentity(company_id=company_id, record_type="invoice", record_id=invoice_id, supplier_id=supplier_id)
        matches = self._by_invoice_number.get((canonical_id(company_id), canonical_id(invoice_id)), [])
        if supplier_id is not None:
            matches = [record for record in matches if canonical_id(record.evidence.supplier_id) == canonical_id(supplier_id)]
        if not matches:
            return NotFound(**self._metadata(), requested_identity=requested)
        if len(matches) > 1:
            candidates = sorted(matches, key=lambda record: canonical_id(record.evidence.supplier_id))
            return Ambiguous(**self._metadata(), requested_identity=requested, candidates=[self._identity(record) for record in candidates])
        return self._found(matches[0])

    def _get_record(self, index, company_id, record_id, record_type) -> Found | NotFound:
        company_id, record_id = _identifier(company_id), _identifier(record_id)
        record = index.get((canonical_id(company_id), canonical_id(record_id)))
        if record is None:
            requested = RecordIdentity(company_id=company_id, record_type=record_type, record_id=record_id)
            return NotFound(**self._metadata(), requested_identity=requested)
        return self._found(record)

    def get_supplier_application(self, company_id: str, application_id: str) -> Found | NotFound:
        return self._get_record(self._applications, company_id, application_id, "supplier_application")

    def get_purchase_request(self, company_id: str, request_id: str) -> Found | NotFound:
        return self._get_record(self._purchases, company_id, request_id, "purchase_request")

    def list_invoices(self, company_id: str, supplier_id: str | None = None, *, offset: int = 0, limit: int = 20) -> InvoicePage:
        company_id = _identifier(company_id)
        supplier_id = _identifier(supplier_id) if supplier_id is not None else None
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Pagination requires integer offset >= 0 and limit between 1 and 100.")
        records = [record for record in self._invoices.values()
                   if canonical_id(record.company_id) == canonical_id(company_id)
                   and (supplier_id is None or canonical_id(record.evidence.supplier_id) == canonical_id(supplier_id))]
        records.sort(key=lambda record: (canonical_id(record.record_id), canonical_id(record.evidence.supplier_id)))
        end = offset + limit
        return InvoicePage(
            **self._metadata(), company_id=company_id, supplier_id=supplier_id,
            items=[self._identity(record) for record in records[offset:end]],
            offset=offset, limit=limit, total=len(records), next_offset=end if end < len(records) else None,
        )
