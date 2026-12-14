# Supplier onboarding policy SUP-001, version 1.0

Business requirement: "Get new suppliers ready for approval without duplicate master
records or incomplete checks. Finance owns bank verification and a person approves creation."
This sample supports new US goods suppliers paid in USD. Services, other countries,
existing-supplier changes, and payment execution are outside its scope.

## Decision rules

First validate the contract and scope. Invalid inputs produce `needs_info` /
`INVALID_INPUT`; unsupported scope produces `needs_info` / `UNSUPPORTED_SCOPE`.
In these cases stop evaluation and assign procurement. Otherwise evaluate every rule:

| Condition | Finding code | Severity | Owner |
| --- | --- | --- | --- |
| Tax document is missing | `MISSING_TAX_DOCUMENT` | needs_info | procurement |
| Registry result is unknown | `IDENTITY_UNCONFIRMED` | needs_info | procurement |
| Registry result is mismatch | `IDENTITY_MISMATCH` | hold | procurement |
| Supplier-master search is incomplete | `INCOMPLETE_DUPLICATE_SEARCH` | needs_info | supplier_master |
| Any candidate supplier ID exists, even if search is incomplete | `POTENTIAL_DUPLICATE` | hold | supplier_master |
| Screening is unknown | `SCREENING_REQUIRED` | needs_info | compliance |
| Known screening result is older than 30 calendar days or dated in the future | `SCREENING_OUTDATED` | needs_info | compliance |
| Screening result is review or blocked, even if stale | `SCREENING_EXCEPTION` | hold | compliance |
| Bank verification is unknown | `BANK_CHECK_REQUIRED` | needs_info | finance |
| Bank verification is pending | `BANK_UNVERIFIED` | hold | finance |

Screening age is `review_on` minus `screening_checked_on`; ages 0 through 30 inclusive
are current. An unknown screening result may have a null date and emits only
`SCREENING_REQUIRED`, not `SCREENING_OUTDATED`. A known result requires a valid date.
Do not clear a known screening exception because its check is stale.

Any hold finding makes status `hold`. Otherwise any needs_info finding makes status
`needs_info`. With no findings return `ready_for_review` and owner
`supplier_master_approver`. With findings, select the owner among findings of the
winning severity, in this order: compliance, finance, supplier_master, procurement.
Report other findings too; owner selection does not discard them.

## Input contract

| Field | Meaning and valid values |
| --- | --- |
| `application_id`, `legal_name`, `registration_id` | Nonempty strings; synthetic identifiers in fixtures |
| `country`, `currency`, `supplier_type`, `request_type` | Supported values: `US`, `USD`, `goods`, `new_supplier` |
| `review_on` | ISO date, YYYY-MM-DD |
| `registry_match` | `matched`, `mismatch`, or `unknown`; based on independent evidence |
| `tax_document_status` | `present` or `missing`; presence is not a legal tax determination |
| `duplicate_search_complete` | Boolean; full supplier-master search, not a partial page |
| `candidate_supplier_ids` | List of nonempty IDs; empty only if no candidates were found |
| `screening_status` | `clear`, `review`, `blocked`, or `unknown` |
| `screening_checked_on` | ISO date for known screening results; null or valid date for unknown |
| `bank_verification` | `verified`, `pending`, or `unknown`; consume finance's result |
| `source_refs` | Nonempty references for `application`, `registry`, `tax_document`, `supplier_master`, `screening`, and `bank_verification` |

All fields are required. A missing document can be evidenced by a checklist reference;
a source reference must never assert that a missing document exists. A failed query
may be referenced as evidence of an unknown result. Do not store tax IDs, account
numbers, or identity documents in the fixture or model output.

## Integration requirements

Production readers must bind registry, screening, and bank results to the same legal
entity as the application. Duplicate candidates require human resolution, not an
automatic merge. No supplier creation or bank-data write is authorized by this skill.
