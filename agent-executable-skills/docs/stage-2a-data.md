# Stage 2A: JSON evidence repository

Stage 2A is complete. It adds typed evidence schemas, a read-only startup repository,
23 synthetic record bundles and repository tests. The SSE server, MCP client and
business-policy checkers were delivered subsequently; see the [checklist](todo.md).
No LLM or API credentials are needed to use this repository.

## Files and snapshot

- `mcp/src/business_data_mcp/schemas.py`: manifest, collections, evidence, identities
  and typed lookup/page responses.
- `mcp/src/business_data_mcp/repository.py`: validated loading, indexing and lookups.
- `mcp/data/demo/manifest.json`: schema `1.0`, dataset `demo-2026-12-v1`, default review
  date `2026-12-09`.
- `mcp/data/demo/invoices.json`: six incoming invoice-review evidence bundles.
- `mcp/data/demo/supplier_applications.json`: eight onboarding bundles.
- `mcp/data/demo/purchase_requests.json`: nine purchase/budget bundles.
- `mcp/tests/test_repository.py`: integrity, retrieval, scoping and snapshot tests.

The review date deliberately matches the original fixtures, including screening-age
and budget-date boundary cases. It is a reference date for repeatable demos, not an
assertion that these records are current. Collection records are incoming review
snapshots, not a complete posted-invoice ledger. Prior invoice history is separate
evidence embedded in each invoice bundle.
Source references are synthetic identifiers for the sample evidence, not external
API connections or independently verified business records.

## Stored contract

Each collection declares `schema_version`, `dataset_version` and `records`.
Each record declares `record_type`, `company_id`, `record_id`, `evidence_version`
and typed `evidence`. Evidence includes the source references required by its skill.
The envelope ID must match the ID inside its evidence.

Only declared fields are accepted, including inside evidence and source references.
This rejects stored expected answers and fields belonging to another evidence type.
Required fields cannot be omitted. Quantities are strict integers, flags are strict
booleans, money is preserved as decimal strings, and dates use YYYY-MM-DD. Invoice
source retrieval timestamps must be UTC and end in Z.

Unknown business facts must use the representations allowed by the skill contract:
for example, `history_complete: false`, `screening_status: unknown` with a null
check date, `supplier_status: unknown` or `budget_complete: false`. A missing tax
document uses `tax_document_status: missing`, with a checklist source reference.
Negative available budget and unverified totals are valid evidence, not storage errors.
Missing required fields, wrong types and malformed amounts are storage errors.

Structural validation does not decide policy eligibility: a non-USD currency,
stale screening check, price difference or unsupported purchase category can remain
well-formed evidence for a later checker to evaluate. The repository does not create
`hold`, `needs_info`, approvals or any other business decision.

## Lookup methods

Construct `EvidenceRepository(data_root)` with the service's configured directory.
All four files are validated before construction succeeds. The constructor accepts
the data root; lookup methods accept only business identifiers, never file paths.

| Method | Key / behavior |
| --- | --- |
| `get_invoice_review_evidence(company_id, invoice_id, supplier_id=None)` | Company and invoice number; supplier resolves ambiguity |
| `get_supplier_application(company_id, application_id)` | Company plus application ID |
| `get_purchase_request(company_id, request_id)` | Company plus request ID |
| `list_invoices(company_id, supplier_id=None, offset=0, limit=20)` | Stable, company-scoped pagination; limit 1–100 |

Identifiers are trimmed and case folded for lookup and uniqueness. Returned record
identities retain their stored spelling. Duplicate composite keys cause startup
failure, including duplicates that differ only in case or surrounding whitespace.
The same invoice number in another supplier/company is a distinct key.

Found responses include identity, `evidence_ref`, evidence version, dataset version,
default review date, actual lookup time and a detached copy of the evidence.
Not-found responses contain the requested identity and no evidence. Ambiguous
responses contain candidate identities from the requested company only. An unknown
or ambiguous ID never selects a default sample record.

Pages contain identifiers, `total`, `next_offset` and
`listing_scope: stored_invoice_records_only`. Listing all pages establishes only the
contents of this collection, not completeness of the supplier's posted invoice history.

## Demo record guide

| Company | Invoice | Supplier | Stored evidence |
| --- | --- | --- | --- |
| DEMO-CO | INV-1042 | SUP-018 | 100 units invoiced, 80 received |
| DEMO-CO | INV-1042 | SUP-019 | 100 units invoiced and received |
| DEMO-CO | INV-2005 | SUP-018 | 80 units invoiced and received |
| DEMO-CO | INV-2006 | SUP-018 | Current invoice ID also appears in prior history |
| DEMO-CO | INV-2007 | SUP-018 | Explicitly incomplete history |
| DEMO-OTHER | INV-1042 | SUP-018 | 50 units; separate company evidence |

`APP-2001` through `APP-2008` follow the onboarding fixture's case order; `PR-3001`
through `PR-3009` follow the purchase fixture's order. Case overrides were expanded
into independent records with unique IDs and new synthetic source references.
Onboarding legal names and registration IDs were also made distinct. Original
fixtures, including their test expectations, remain unchanged outside server data.

For example, `APP-2002` is missing its tax document, `PR-3002` requests USD 12,500
against USD 10,000 available, and `INV-1042` requires supplier context in DEMO-CO.
These facts describe the snapshots; no computed decision is stored in their JSON.

## Snapshot and error boundaries

The repository reads fixed collection filenames from the configured root. Resolved
file targets must remain inside that root, including symlink targets. Malformed JSON,
duplicate JSON members, unsupported schema versions, mismatched dataset versions,
duplicate business keys and unreadable files raise `RepositoryLoadError`. Errors
name the affected collection without echoing raw evidence or absolute data paths.
They are execution failures, not not-found business outcomes.

There are no persistence/write methods. Changing a returned list or model cannot
change the loaded evidence. Disk edits are visible only to a new repository instance;
the server reloads by restarting. Evidence references are deterministic
content hashes of the dataset version and stored record, including company and
source provenance. They change when that evidence changes, but not with lookup time.
They identify content; they are not authorization tokens. Binding references to a
successful lookup in the current application run is implemented by the SSE client.

Company filters are part of lookup correctness, not production authentication.

## Verification

From the repository root:

```powershell
uv --directory mcp run --locked pytest -q
```

The suite covers different IDs, unknown IDs, supplier ambiguity, company boundaries,
all 17 expanded fixture cases, strict types and dates, explicit unknown facts, duplicate
keys, invalid JSON, dataset/identity mismatch, pagination, detached return values,
new records after reload and evidence-hash changes. It also scans all demo JSON for
expected-answer fields.

Result: 41 service tests passed, including 40 repository tests and the independent
Stage 1 environment check. No model requests or live SSE connections were needed.

On Windows accounts that cannot create a symlink, the root-confinement test simulates
the resolved external target while retaining a real readable outside file. It does
not silently skip the boundary check. Live SSE round trips are documented in the
[SSE service guide](stage-2b-sse.md).
