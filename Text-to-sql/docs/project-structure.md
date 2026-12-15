# Project structure

Status: directories and documentation are created; application modules, configuration, migrations, and tests remain to be implemented. Empty directories contain `.gitkeep` placeholders.

```text
text-to-sql-llamaIndex/
|-- README.md
|-- .gitignore
|-- docs/
|   |-- README.md
|   |-- implementation-plan.md
|   |-- project-structure.md
|   |-- provider-plan.md
|   |-- todo.md
|   `-- conversation-notes.md
|-- src/
|   `-- text_to_sql/
|       |-- api/
|       |-- catalog/
|       |-- grounding/
|       |-- generation/
|       |-- validation/
|       |-- execution/
|       `-- observability/
|-- configs/
|   `-- business/
|-- migrations/
|-- scripts/
|-- data/
|   |-- raw/
|   |-- prepared/
|   `-- catalog/
|-- benchmarks/
|   |-- questions/
|   `-- expected_results/
|-- tests/
|   |-- unit/
|   |-- integration/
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
| `src/text_to_sql/validation` | PostgreSQL SQL parsing, object resolution, parameter validation, and policy decisions |
| `src/text_to_sql/execution` | Restricted connections, current-access checks, timeouts, cancellation, bounded results; sole generated-SQL executor |
| `src/text_to_sql/observability` | Correlation IDs, redacted audit records, metrics, catalog freshness |

Schema inspection and ingestion use separately scoped connections from generated-query execution. Runtime access policies must come from trusted application configuration and database privileges, not model-provided values or editable business descriptions.

Provider integration remains planned work. Keep DeepSeek and Bailian credentials, endpoints, timeouts, and model settings separate. Version embedding artifacts by model and dimensions. See the [provider integration plan](provider-plan.md) for the documentation-only configuration specification.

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

- `pyproject.toml` and the chosen dependency lockfile.
- A credential-free `.env.example` after settings are finalized and implementation is requested; no configuration file is added by this documentation update.
- Local PostgreSQL setup configuration after selecting the supported version.
- Package entry points and Python modules within the directories above.
- Executable migrations, ingestion and refresh commands, and meaningful tests.

These files are deliberately not represented as runnable or completed in this scaffold. Follow the phases in [the implementation plan](implementation-plan.md).
