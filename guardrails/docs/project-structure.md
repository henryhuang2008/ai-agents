# Project Structure

> **Update:** Live model calls use the LiteLLM Python SDK directly. The proxy
> topology and gateway configuration described below are historical.

The implementation and deterministic test scaffold now exist. Live DeepSeek
acceptance remains credential-dependent.

The implementation package is organized by responsibility under `src/guardrails_agent/`:
`config`, `domain`, `graph`, `guardrails`, `observability`, `providers`, `retrieval`,
`storage`, and `tools`.

## Current filesystem

The planning phase creates these Markdown files and empty working directories. No Python files, dependency manifests, lockfiles, environment files, data fixtures, or runtime artifacts are created.

- `README.md`
- `todo.md`
- `docs/plan.md`
- `docs/architecture.md`
- `docs/litellm.md`
- `docs/project-structure.md`
- Empty directories under `gateway/`, `src/guardrails_agent/`, `tests/`, `data/`, and `evals/` as shown below.

Empty directories are a local scaffold and are not preserved by Git unless files are added later.

## Proposed implementation layout

Every non-Markdown file below is planned, not implemented. The root `main.py` remains the application script entry point; LiteLLM Proxy is a separate required service, not a replacement entry point.

```text
guardrails/
|-- README.md
|-- todo.md
|-- main.py                         # Planned: thin Python script entry point
|-- pyproject.toml                  # Planned: package metadata, dependencies, tool settings
|-- uv.lock                         # Planned: reproducible dependency resolution
|-- .python-version                 # Planned: selected Python version
|-- .env.example                    # Planned: names/placeholders only, no credentials
|-- .gitignore                      # Planned: secrets, environments, runtime data
|-- docs/
|   |-- plan.md
|   |-- architecture.md
|   |-- litellm.md
|   |-- project-structure.md
|   |-- threat-model.md             # Planned
|   |-- policy-catalog.md           # Planned
|   |-- evaluation-report.md        # Planned
|   `-- runbook.md                  # Planned, includes gateway operation
|-- gateway/
|   `-- litellm.yaml                # Planned only: alias, policies, limits, env references
|-- src/
|   `-- guardrails_agent/
|       |-- config/                 # Gateway URL/key/alias, limits, configuration validation
|       |-- domain/                 # Actors, permissions, refund rules, schemas
|       |-- graph/                  # State, nodes, routing, bounded execution
|       |-- guardrails/             # Input/context/output checks and decision contract
|       |-- providers/              # Required LiteLLM client adapter and fake model
|       |-- retrieval/              # Authorized local lookup, source metadata, evidence checks
|       |-- tools/                  # Narrow guarded tools and simulated action adapters
|       |-- storage/                # Tenant-scoped records, checkpoints, approvals, idempotency
|       `-- observability/          # Redacted audit events, traces, usage measurements
|-- data/
|   |-- synthetic/                  # Planned synthetic actors, tenants, orders, notes
|   `-- policies/                   # Planned approved support-policy fixtures
|-- tests/
|   |-- unit/                       # Deterministic policies, parsing, redaction, budgets
|   |-- integration/                # Graph, gateway/provider contract, storage, resume behavior
|   `-- security/                   # Unauthorized effects, leakage, injection containment
`-- evals/
    |-- cases/                      # Versioned legitimate and adversarial scenarios
    `-- baselines/                  # Sanitized evaluation summaries and comparison metadata
```

Package initializer files and individual module names will be chosen during implementation. Avoid naming the package simply `guardrails`, which could conflict with an installed framework.

## Component ownership

| Component | Owns | Must not own |
| --- | --- | --- |
| `main.py` | Startup, validated settings, selected scenario, exit status | Business policy, embedded credentials, or a large agent implementation. |
| `config/` | Application gateway URL/credential/alias, limits, feature flags, policy versions | Upstream DeepSeek keys or user-controlled identity claims. |
| `gateway/` | Planned LiteLLM alias mapping, authentication, blocking checks, limits, upstream environment references | Literal credentials, business authorization, or real customer data. |
| `domain/` | Canonical permission and business-rule decisions | Model-dependent authorization. |
| `graph/` | Workflow ordering, stopping, approval routing, bounded loops | Privileged access that bypasses tools. |
| `guardrails/` | Validation, transformations, rule outcomes | Replacing backend authorization with classifier scores. |
| `providers/` | LangChain-to-LiteLLM invocation, message/tool schemas, deadlines, normalized errors and usage | Direct DeepSeek access, new provider selection, or nested automatic retries. |
| `retrieval/` | Authorized retrieval and provenance | Loading all tenants' data and filtering only after generation. |
| `tools/` | Narrow actions, fresh checks, approval verification | Arbitrary shell, SQL, network, or filesystem access. |
| `storage/` | Persistence, ownership, retention, durable action outcomes | Cross-session memory without explicit scope. |
| `observability/` | Privacy-safe evidence and metrics | Unrestricted raw content capture. |

## Dependency and artifact policy

Use uv-managed project dependencies rather than ad hoc global package installation. Plan for LangGraph, the LangChain OpenAI-compatible client, and required LiteLLM Proxy dependencies; verify exact packages and compatibility before pinning. If a separate uv group organizes gateway packages, it is still required for live mode. Separate development/evaluation packages where appropriate; do not add a direct DeepSeek integration for a bypass route.

Future runtime state, credentials, local databases, logs, and reversible PII mappings must be excluded from version control. Gateway configuration may contain environment references and safe policy settings, never literal upstream or gateway keys. Decide writable locations and retention during implementation. Commit only clearly synthetic fixtures and sanitized evaluation summaries.

## Intended execution contract

After implementation, `uv run python main.py` starts the local synthetic demonstration. Optional script arguments for scenario selection, offline execution, and evaluation will be designed in Stage 1. The package must be installed through the uv project configuration so the script can import from `src/` without manual path modification.

Live mode first checks that the separately started uv-managed LiteLLM Proxy is reachable and correctly configured. Missing gateway configuration or failed readiness produces a controlled error, never a direct DeepSeek call. Offline mode uses fakes and needs neither proxy nor credentials. Detailed startup/shutdown commands and safe service binding will be documented during implementation; no gateway configuration or launcher is created in this planning phase.

The default demo must not contact a payment system, send email, choose a new model provider, or run an unbounded evaluation campaign.
