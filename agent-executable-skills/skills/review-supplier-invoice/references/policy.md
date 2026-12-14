# Illustrative policy AP-001, version 1.0

This is a fictional distributor's policy for a realistic three-way invoice match.
It is not a claim about a particular company or a substitute for its approved policy.

Business request: "Reduce manual matching work while preventing duplicate invoices
and invoices for goods we have not received. AP must retain approval authority."

| Business requirement | Executable rule | Outcome and owner |
| --- | --- | --- |
| Evidence must be complete | Required fields valid; supplier/PO/item identity verified upstream; receipt and prior-invoice histories complete | Otherwise `needs_info`, AP analyst |
| Scope is deliberately narrow | Single-line USD goods invoice; integer units; net amount excludes tax, shipping and discounts; no returns or credit notes | Other cases `needs_info`, AP analyst |
| Do not process the same invoice twice | Current invoice ID, trimmed and case folded, appears in complete supplier-scoped prior IDs | `hold`, AP analyst |
| Invoice must be internally consistent | Net amount equals quantity times invoiced unit price, exactly to cents | Otherwise `hold`, AP analyst |
| Price must match the approved PO | Invoiced unit price equals PO unit price; zero tolerance | Otherwise `hold`, purchasing |
| Do not exceed the PO | Current quantity + previously invoiced quantity <= ordered quantity | Otherwise `hold`, purchasing |
| Only invoice accepted goods | Current quantity + previously invoiced quantity <= cumulative received quantity | Otherwise `hold`, receiving |
| Clean matches still need approval | All applicable checks pass | `ready_for_review`, AP approver |

When several rules fail, report all findings. Owner precedence is AP analyst for
duplicate or arithmetic issues, then purchasing, then receiving. Other findings
remain visible for coordinated resolution. No financial transaction is executed.

## Structured input contract

The fixture shows every required field. `invoice_id`, `supplier_id`, `po_id`, and
`item_id` are nonempty strings. `currency` is `USD`. `line_count` is integer 1.
`history_complete` is a boolean. `quantity`, `ordered_quantity`,
`received_quantity`, and `previously_invoiced_quantity` are integer unit counts;
the current quantity must be positive and the others nonnegative.
`unit_price`, `po_unit_price`, and `net_amount` are nonnegative decimal strings
with at most two fractional digits, without exponents or separators.
`prior_invoice_ids` is a list of nonempty strings scoped to `supplier_id`.
`source_refs` maps `invoice`, `purchase_order`, `receipts`, and `prior_invoices`
to nonempty provenance strings. `retrieved_at` is a UTC ISO timestamp ending in Z.

`scope` must be `single-line-goods-net-no-adjustments`; setting it requires checking
the raw documents for tax, freight, discounts, returns and credit-note adjustments.
The helper cannot verify document extraction, source authenticity, history
completeness, or declared scope. Those are agent and integration responsibilities.

## Production integration

Provide authorized invoice, PO, receipt and ledger readers; map their actual response
schemas to this contract. A failed or partial query cannot establish completeness.
Store recommendations with the policy version and evidence snapshot for later review.
Re-read relevant records before any separately authorized ERP write, because another
worker may have changed them. A future posting integration needs its own permissions,
duplicate protection, transaction handling and retry rules.

Evaluate with known reviewed invoices before rollout. Measure match agreement with AP,
missed exceptions, reviewer corrections, review time and age of unresolved cases.
Do not present time savings as achieved until measured.
