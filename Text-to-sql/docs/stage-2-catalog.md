# Stage 2 schema catalog

The first local catalog covers eight source tables, four reporting views, five declared foreign keys, and two reviewed joins. Each analyst profile can see its two approved reporting views.

## Refresh and inspect

Run these commands from the project root with the [Stage 1 database](stage-1-setup.md) running.

```powershell
uv sync --locked
uv run --locked python -m text_to_sql.catalog refresh
uv run --locked python -m text_to_sql.catalog status
uv run --locked python -m text_to_sql.catalog context --profile sales
uv run --locked python -m text_to_sql.catalog context --profile delivery
```

- `refresh` reads PostgreSQL system catalogs as `olist_catalog` in a read-only, repeatable-read transaction. It records qualified names, ordered columns, types, declared nullability, keys, foreign keys, comments, and view definitions without querying business rows.
- `status` shows the latest check time, active version, eligible objects, diagnostics, and changes. An unchanged refresh keeps its version and publication timestamp.
- `context` intersects the published catalog with current PostgreSQL privileges and object fingerprints. It withholds objects that changed or lost access and returns the active profile's approved columns, keys, joins, and business definitions.

The CLI profile is for local verification. In the application, resolve it from trusted authentication before calling the catalog. Permissions are checked at inspection time, and execution needs its own access checks.

## Maintain access and business definitions

| File | Responsibility |
| --- | --- |
| `configs/catalog-policy.yaml` | Inspection schemas, explicit object and column allowlists, and the PostgreSQL login for each profile |
| `configs/business/olist.yaml` | Object descriptions, grain, synonyms, metric formulas, reporting dates, and reviewed relationships |

New objects and columns stay internal until both explicit policy and PostgreSQL permissions allow them. Missing approved columns withhold the object. Missing metric or join inputs raise diagnostics. A possible rename requires an explicit update to the policy and business metadata before refreshing.

The ignored `data/catalog` directory holds full snapshots. Keep these files internal because they contain private schema metadata, comments, and view definitions. Send only filtered context to future retrieval and generation.

The content hash covers structural metadata, business definitions, and effective profile eligibility. A database lock serializes refreshes and `current.json` is replaced atomically after the version copy is written. The active version survives publication failures. Future retrieval caches should use the filtered context fingerprint, which includes the profile and catalog version. Provider-backed retrieval, periodic refresh, and the refresh API are planned for later stages.

## Verify against PostgreSQL

Three integration checks passed on PostgreSQL 17.12. They covered baseline metadata and roles, stable versions, additions and removals, column allowlists, rename detection, live permission revocation, and failed publication. The schema-change check rolls back its isolated DDL and grants.

```powershell
$env:OLIST_CATALOG_INTEGRATION = '1'
uv run --locked python -m unittest discover -s tests/integration -p test_stage2_catalog.py -v
```
