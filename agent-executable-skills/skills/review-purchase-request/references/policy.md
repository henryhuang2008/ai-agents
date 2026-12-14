# Purchase request policy PUR-001, version 1.0

Business requirement: "Check requests before buyers create purchase orders. Confirm
there is budget and an eligible supplier, and route to the right approval level."
This illustrative policy covers US goods purchases in USD, one department and budget
period per request. Services and recurring commitments require separate review.

## Decision rules

First validate input types and supported scope. Invalid inputs return `needs_info` /
`INVALID_INPUT`; unsupported scope returns `needs_info` / `UNSUPPORTED_SCOPE`.
Stop in those cases, with owner `procurement` and approver role null.
Otherwise evaluate every applicable rule:

| Condition | Finding code | Severity | Owner |
| --- | --- | --- | --- |
| Justification is empty or whitespace | `MISSING_JUSTIFICATION` | needs_info | requester |
| Total has not been verified against request evidence | `TOTAL_UNVERIFIED` | needs_info | requester |
| Supplier lookup is unknown | `SUPPLIER_UNCONFIRMED` | needs_info | procurement |
| Supplier is inactive or blocked | `SUPPLIER_INELIGIBLE` | hold | procurement |
| Budget snapshot is incomplete, for another department/period, or includes this request | `BUDGET_UNCONFIRMED` | needs_info | budget_owner |
| Budget snapshot date differs from review date | `BUDGET_OUTDATED` | needs_info | budget_owner |
| Verified total exceeds confirmed, current available budget | `BUDGET_EXCEEDED` | hold | budget_owner |

A budget is confirmed only if `budget_complete` is true, `budget_includes_request`
is false, and budget department and period equal the request's. It is current only
when `budget_as_of` equals `review_on`. Do not emit `BUDGET_EXCEEDED` if the total
is unverified or the budget is unconfirmed or outdated. An exact budget match passes.
Available budget is net of other approved commitments, not an original annual allocation.

Any hold finding makes status `hold`; otherwise any needs_info finding makes status
`needs_info`. If there are no findings, status is `ready_for_review` and next owner
is the required approver role. Among findings of the winning severity, owner precedence
is procurement, budget_owner, requester. Retain every supported finding.

## Approval matrix

Use the all-inclusive `requested_total`. Request urgency does not change authority.

| Amount in USD | Required approver role |
| --- | --- |
| Greater than 0 and at most 1,000.00 | `line_manager` |
| Greater than 1,000.00 and at most 10,000.00 | `department_head` |
| Greater than 10,000.00 | `finance_director` |

Return this role even on held requests when the total is verified. Return null if
the total is unverified or initial input/scope validation fails. An approval role
does not constitute approval; resolve people and prevent self-approval in the live system.

## Input contract

All fields are required. Unknown source results must be represented explicitly.

| Field | Meaning and valid values |
| --- | --- |
| `request_id`, `requester_id`, `department_id`, `supplier_id`, `budget_period` | Nonempty strings; period is a business-system identifier |
| `country`, `currency`, `purchase_type`, `recurring` | Supported values: `US`, `USD`, `goods`, false |
| `business_justification` | String, possibly empty to exercise missing-evidence handling |
| `requested_total` | Positive decimal string, at most two fractional digits, all-inclusive |
| `total_verified` | Boolean; complete total checked against request evidence |
| `available_budget` | Signed decimal string with at most two fractional digits; negative balance is valid evidence, not a schema error |
| `supplier_status` | `active`, `inactive`, `blocked`, or `unknown` |
| `budget_complete`, `budget_includes_request` | Booleans describing the budget snapshot |
| `budget_department_id`, `budget_snapshot_period` | Nonempty strings identifying budget scope |
| `budget_as_of`, `review_on` | ISO dates, YYYY-MM-DD |
| `urgency` | `normal` or `urgent`; does not bypass rules |
| `source_refs` | Nonempty references for `request`, `supplier_master`, `budget`, `approval_matrix` |

Money strings must use ordinary decimal notation without commas, exponents, NaN or
infinity. Treat booleans as booleans rather than numeric amounts. A failed budget
lookup may use an explicitly incomplete placeholder balance; never compare that
placeholder with the requested total.

## Integration requirements

Read request totals, supplier eligibility and available budget from authorized systems.
Do not assume invoice amounts are suitable purchase-request totals. Refresh budget
and eligibility again before any future, separately authorized reservation or PO creation;
another request can consume funds after this recommendation.
