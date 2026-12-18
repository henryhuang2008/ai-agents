# Project structure

The project includes local database setup, catalog grounding, SQL proposal generation, and controlled query execution. Empty directories contain `.gitkeep` placeholders for later stages.

```text
Text-to-sql/
|-- README.md
|-- .gitignore
|-- .env.example
|-- compose.yaml
|-- pyproject.toml
|-- uv.lock
|-- docs/
|   |-- README.md
|   |-- implementation-plan.md
|   |-- project-structure.md
|   |-- provider-plan.md
|   |-- stage-0-decisions.md
|   |-- stage-1-setup.md
|   |-- stage-2-catalog.md
|   |-- stage-3-grounding.md
|   |-- stage-4-generation.md
|   |-- stage-5-execution.md
|   |-- todo.md
|   `-- conversation-notes.md
|-- src/
|   `-- text_to_sql/
|       |-- api/
|       |-- catalog/
|       |   |-- __main__.py
|       |   |-- postgres.py
|       |   `-- snapshot.py
|       |-- grounding/
|       |   |-- __main__.py
|       |   |-- providers.py
|       |   `-- retrieval.py
|       |-- generation/
|       |   |-- __main__.py
|       |   |-- contract.py
|       |   `-- proposal.py
|       |-- validation/
|       |-- execution/
|       |   |-- __main__.py
|       |   |-- policy.py
|       |   `-- runner.py
|       `-- observability/
|-- configs/
|   |-- catalog-policy.yaml
|   `-- business/
|       |-- grounding.yaml
|       `-- olist.yaml
|-- migrations/
|   `-- 001_olist.sql
|-- scripts/
|   `-- stage1.py
|-- data/
|   |-- raw/
|   |-- prepared/
|   `-- catalog/
|-- benchmarks/
|   |-- questions/
|   |   `-- stage3_grounding.json
|   `-- expected_results/
|-- tests/
|   |-- unit/
|   |-- integration/
|   |   |-- test_stage2_catalog.py
|   |   |-- test_stage3_grounding.py
|   |   |-- test_stage4_generation.py
|   |   `-- test_stage5_execution.py
|   |-- security/
|   `-- evaluation/
`-- reports/
```

## Application boundaries

| Directory | Intended responsibility |
| --- | --- |
| `src/text_to_sql/api` | FastAPI routes, typed request/response contracts, authentication integration, trusted identity resolution |
| `src/text_to_sql/catalog` | PostgreSQL inspection, metadata merging, fingerprints, catalog versions, schema synchronization, eligibility metadata |
| `src/text_to_sql/grounding` | Permission-filtered LlamaIndex retrieval, Bailian embedding integration, and approved join-path expansion |
| `src/text_to_sql/generation` | Prompt construction, DeepSeek integration, structured SQL proposals, clarification handling; no execution |
| `src/text_to_sql/validation` | Reserved for later validation workflows |
| `src/text_to_sql/execution` | SQL policy, current-access checks, restricted connections, timeouts, cancellation, and bounded results |
| `src/text_to_sql/observability` | Correlation IDs, redacted audit records, metrics, catalog freshness |

Schema inspection and ingestion use separately scoped connections from generated-query execution. Runtime access policies must come from trusted application configuration and database privileges, not model-provided values or editable business descriptions.

Stage 3 keeps DeepSeek and Bailian credentials, endpoints, and timeouts separate. The authorized embedding cache is versioned by profile, catalog, provider settings, and text preparation. See the [Stage 3 guide](stage-3-grounding.md) for setup and verification.

Stage 4 generates typed PostgreSQL proposals and exposes a redacted trace. The generation package uses a chat-only provider interface. See the [Stage 4 guide](stage-4-generation.md).

## Supporting directories

| Directory | Intended contents |
| --- | --- |
| `configs/business` | Reviewed YAML descriptions, synonyms, metric definitions, table grain, and approved joins |
| `migrations` | Versioned tables, constraints, reporting views, roles, grants, and policy changes |
| `scripts` | Dataset loading, catalog refresh, and evaluation entry points |
| `data/raw` | Downloaded source files; excluded from version control |
| `data/prepared` | Local transformed datasets; excluded from version control |
| `data/catalog` | Generated catalog snapshots and retrieval artifacts; excluded from version control |
| `benchmarks/questions` | Sanitized versioned questions, required context, access profiles, and expected behavior |
| `benchmarks/expected_results` | Small reviewed public/synthetic expected outputs or reference queries; never enterprise extracts |
| `tests/unit` | Focused checks for metadata comparison, relationship expansion, parsing, and contracts |
| `tests/integration` | Real PostgreSQL ingestion, synchronization, pooling, and execution checks |
| `tests/security` | Permission boundaries, prohibited operations, function policy, user isolation, and resource controls |
| `tests/evaluation` | Retrieval and result-correctness evaluation harness |
| `reports` | Generated local evaluation summaries; excluded from version control |

Business metadata and sanitized benchmark fixtures belong in version control. Credentials, downloaded datasets, generated indexes, raw execution logs, and enterprise data do not. Catalog snapshots can reveal sensitive metadata and need appropriate storage access even when they contain no table rows.

## Files to add during implementation

- Package entry points and Python modules within the directories above.
- Scheduled and administrative catalog refresh, application integration tests, and the evaluation harness.

For the existing database commands, see the [Stage 1 setup guide](stage-1-setup.md).
