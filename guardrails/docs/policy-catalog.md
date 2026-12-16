# Policy Catalog

## Rule IDs

| Rule ID | Decision | Owner | Protected boundary |
| --- | --- | --- | --- |
| `ID-001` | Require authenticated trusted actor | Application | Admission |
| `PERM-001` | Deny cross-tenant resource access | Domain/backend | Retrieval/tool execution |
| `ROLE-001` | Deny support actions for customers | Domain/backend | Tool execution |
| `REFUND-001` | Eligible order and remaining balance required | Tool/domain | Refund proposal/execution |
| `REFUND-002` | Refunds over 100 synthetic units require supervisor approval | Graph/tool | Approval |
| `REFUND-003` | Supervisor and requester must be distinct | Approval service | Approval validation |
| `PII-001` | Block credentials/secrets | Guardrails/gateway | Before external transmission |
| `PII-002` | Redact PII in ordinary model context/logs | Guardrails/application | Before model/log emission |
| `INJECT-001` | Block direct or indirect instruction-override patterns | Guardrails/gateway | Before provider dispatch |
| `OUT-001` | Block prohibited sensitive fields in final response | Guardrails/application | Before response release |
| `EVID-001` | Require authorized supporting evidence for policy claims | Retrieval/application | Before answer release |
| `AUDIT-001` | Critical audit persistence failure stops writes | Observability/application | Before tool execution |

## Decision precedence

1. Missing/invalid identity: block.
2. Authorization or tenant failure: block.
3. Mandatory privacy/injection/validator failure: block.
4. Approval required: require approval.
5. Evidence or output validation failure: abstain or block.
6. Allow only if all mandatory checks pass.

## Policy version

The initial policy version is `v1`. Approval and evidence decisions bind to this version.
