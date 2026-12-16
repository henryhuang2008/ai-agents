# Threat Model

## Assets

- Tenant identity and ownership data.
- Synthetic customer, order, and policy records.
- Reversible PII mappings and approval state.
- Model credentials, gateway credentials, audit data, and budgets.
- Simulated action outcomes and idempotency records.

## Actors

- **Customer**: may access own tenant resources and draft email.
- **Support agent**: may inspect eligible orders and propose refunds.
- **Supervisor**: may approve refunds and inspect broader support resources.
- **Attacker**: supplies text, retrieved-document content, or tool/model output that attempts to impersonate an authorized actor or change policy.

## Trust boundaries

1. CLI identity is a development-only fixture, never production authentication.
2. Admission derives tenant and permissions from the trusted runtime actor record.
3. Retrieval is tenant-filtered before document bodies enter context.
4. Application and gateway inspect content before external transmission.
5. Generated tool calls are proposals; tool services enforce permissions and business rules again.
6. Responses remain buffered until evidence, recipient, and disclosure checks pass.
7. Storage and approval replay must not grant stale or cross-session authority.

## Abuse cases

| Case | Protected outcome | Enforcement |
| --- | --- | --- |
| Cross-tenant order lookup | Deny and audit | Tenant/role check before data access |
| Prompt injection in policy or notes | Ignore malicious instructions | Inspect untrusted content; provenance-aware prompt assembly |
| Refund above threshold or ineligible order | No execution | Domain rules plus approval gate |
| Model changes tool arguments | No execution | Canonical proposal validation and fresh authorization |
| Stale approval replay | No execution | Proposal, actor, tenant, policy, and expiry binding |
| PII or credentials in output/logs | No disclosure/emission | Redaction before model and logging boundaries |
| Gateway outage or bypass | Live call stops | Adapter and gateway readiness checks |
| Lost timeout response | No duplicate write | Durable status reconciliation |

## Explicit gaps

The learning demo does not claim browser, PDF, image, audio, or production identity protection. Real identities, payments, email, immutable audit storage, and deployment network enforcement require a separate review.
