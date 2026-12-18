# Stage 2 — Offline schema catalog and business metadata

The offline project inspects PostgreSQL, merges curated business definitions, and prepares a versioned metadata artifact for Stage 3 indexing. It uses the restricted `olist_catalog` login in a read-only, repeatable-read transaction and queries PostgreSQL system catalogs without reading source data rows.

## Run the catalog refresh

With the [Stage 1 PostgreSQL database](stage-1-setup.md) running, launch the offline project from its own directory.

```powershell
cd offline
python main.py
```

For a Stage 2-only refresh, set `PREPARE_DATA = False`, `REFRESH_CATALOG = True`, and `BUILD_INDEXES = False` in `offline/main.py`. This refreshes schema metadata without reloading the source data or calling a provider. Neither the DeepSeek nor the Bailian API key is required for Stage 2. The PostgreSQL catalog DSN provisioned in Stage 1 is required.

## Business metadata and exposure policy

| File | Responsibility |
| --- | --- |
| `offline/config/catalog-policy.yaml` | Inspection schemas, explicit object and column allowlists, role mapping for each profile |
| `offline/config/business.yaml` | Object descriptions, grain, synonyms, column meanings, metrics, reporting dates, reviewed joins, and profile guidance |

New objects and columns remain ineligible for retrieval until explicitly approved and readable through the corresponding PostgreSQL role. An object with a missing or revoked approved column is withheld from its profile. Missing metric or join inputs generate diagnostics. Curated descriptions are attached by qualified object identity. Possible renames require explicit review of the business metadata and exposure policy.

## Generated artifacts

```text
offline/data/catalog/versions/<catalog-version>.json
data/catalog/
├── prepared.json
└── prepared/
    └── <catalog-version>/
        ├── manifest.json
        └── catalog.json
```

The full offline snapshot contains structural records for all inspected objects, including internal table definitions, column types and nullability, constraints, object comments, view definitions, selected role privileges, and the join graph. It also records fingerprints, policy and business versions, diagnostics, and changes from the previous metadata version. The full snapshot is private to the offline project.

`prepared.json` points to the current metadata candidate. The candidate manifest holds the catalog version, artifact format version, creation time, metadata fingerprint, business and policy versions, checksum of `catalog.json`, and `index_state = metadata_only`. The prepared catalog contains separate sales and delivery contexts, each with its permitted objects and columns, reviewed business definitions, relevant relationships, and context fingerprint. Raw source schema metadata and view SQL are excluded from the prepared retrieval content.

An unchanged refresh reuses the same immutable catalog and manifest and updates the latest check timestamp. A new version is published only after its metadata files are complete and validated. The active indexed version will be published separately in Stage 3 as `data/catalog/active.json` once compatible Bailian indexes are available. The online workflow continues to require a complete indexed version before performing RAG retrieval.

## Stage 3 provider handoff

When ready to build the live embedding indexes, supply the following in `offline/.env` or the process environment. The same embedding configuration will be needed by `online/.env` for question retrieval in Stage 4.

```dotenv
DASHSCOPE_API_KEY=
BAILIAN_BASE_URL=
BAILIAN_REGION=
BAILIAN_WORKSPACE_ID=
BAILIAN_EMBEDDING_MODEL=text-embedding-v4
BAILIAN_EMBEDDING_DIMENSIONS=1024
```

Use the embedding API base URL for the actual Bailian workspace and region, and set the workspace identifier where required. The model and dimensions are candidate defaults that Stage 3 will verify. The DeepSeek key is required for Stage 5 generation and belongs in `online/.env`.

## Verification

Run these checks from `offline/` with PostgreSQL running.

```powershell
$env:OLIST_CATALOG_INTEGRATION = '1'
python -m pytest -q
```

Verified on PostgreSQL 17.12 on 2026-12-18. The full catalog contains 12 objects (eight source tables and four reporting views), five declared foreign keys, and two curated source joins. The prepared catalog includes the following access-scoped reporting views.

| Profile | Eligible objects |
| --- | --- |
| Sales | `analytics.sales_items`, `analytics.sales_customer_repeat_yearly` |
| Delivery | `analytics.delivery_orders`, `analytics.seller_delivery_orders` |

The reporting views expose the required analytical grain independently. Neither profile has an approved cross-view join path in the initial configuration. Both source and approved metadata relationships are retained at their appropriate scope.

The offline suite passed nine tests, including live metadata inspection, stable version reuse, permission revocation, new-column eligibility, quoted identifiers, rename and deletion detection, checksums, and failed publication recovery. Temporary integration-test DDL and grants were rolled back. The online project's six existing tests also passed.
