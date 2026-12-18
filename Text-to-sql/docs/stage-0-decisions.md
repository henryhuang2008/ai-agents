# Stage 0 — Setup and pilot decisions

The first implementation uses independent offline and online projects, PostgreSQL 17, and Olist e-commerce analytics. Business definitions and performance thresholds in this document are proposed working defaults for the local pilot. Review them before enterprise use.

## Project setup

| Project | Entry point | Purpose |
| --- | --- | --- |
| `offline/` | `python main.py` | Prepare and publish schema metadata and embedding indexes |
| `online/` | `python main.py` | Load a published catalog and answer questions against PostgreSQL |

Each directory has its own `pyproject.toml`, `.env.example`, editable `main.py` defaults, and tests. On Windows, run the following separately in each project directory after installing its dependencies.

```powershell
uv sync
.\.venv\Scripts\Activate.ps1
python main.py
python -m unittest discover -s tests -v
```

Stage 0 entry points report setup status. Subsequent stages supply the catalog-building and query workflows.

## Environment and credentials

Use Python 3.12. The local PostgreSQL database will be `commerce_analytics`, with source tables in `commerce` and reporting views in `analytics`. Stage 1 provisions the database logins and records the actual local server configuration.

The settings modules read environment variables and optionally a project-local `.env` file when it exists. Existing environment values take precedence. Copy the relevant `.env.example` into each project's `.env` when settings are available. Keep credentials out of tracked files.

| Project | Credential setting | Associated role or provider |
| --- | --- | --- |
| Offline | `OFFLINE_INGEST_DSN` | Ingestion role |
| Offline | `OFFLINE_CATALOG_DSN` | Metadata inspection role |
| Offline and online | `DASHSCOPE_API_KEY` | Bailian embeddings |
| Online | `ONLINE_SALES_DSN` | Restricted sales analyst role |
| Online | `ONLINE_DELIVERY_DSN` | Restricted delivery analyst role |
| Online | `DEEPSEEK_API_KEY` | DeepSeek generation |

Each database DSN uses a PostgreSQL connection URI with the corresponding login, password, local host/port, and database name. Stage 1 determines the final credentials and grants. The user will supply DeepSeek and Bailian settings when available. Stage 3 verifies Bailian's workspace endpoint, model and dimensions, and Stage 5 verifies DeepSeek. The configured starting model names are `deepseek-flash` and the candidate `text-embedding-v4` with 1,024 dimensions.

## Catalog handoff

The projects exchange published data through `data/catalog/`. The starting artifact format is JSON metadata plus persistent per-profile vector indexes.

```text
data/catalog/
├── prepared.json
├── prepared/
│   └── <metadata-version>/
│       ├── manifest.json
│       └── catalog.json
├── active.json
└── versions/
    └── <catalog-version>/
        ├── manifest.json
        ├── catalog.json
        └── indexes/
            ├── sales/
            └── delivery/
```

`prepared.json` identifies an approved metadata candidate for offline indexing. `active.json` contains `catalog_version`, which identifies a complete indexed version directory using letters, digits, hyphens, and underscores. The manifest contains `artifact_format_version` (initially `1`) and the matching `catalog_version`. The catalog JSON holds approved objects, relationships, business metadata, and profile eligibility.

The Stage 0 online reader opens an immutable version using the active pointer and verifies the manifest format and version identity. Its fixture test requires no offline imports. Stage 2 defines the detailed catalog records, Stage 3 implements complete index publication, and Stage 4 enforces current permissions, artifact freshness, embedding compatibility, and integrity before RAG retrieval.

## Initial access matrix

Use the following proposed profiles for development. Stage 1 establishes and tests the actual database grants. Stage 2 defines exact eligible columns and retrieval objects.

| Profile | Permitted reporting views | Intended grain |
| --- | --- | --- |
| Sales | `analytics.sales_items`, `analytics.sales_customer_repeat_yearly` | Individual order items and annual repeat-customer aggregates |
| Delivery | `analytics.delivery_orders`, `analytics.seller_delivery_orders` | Individual orders and distinct order-seller pairs |

Analyst roles require read-only access to the approved view columns. Ingestion and catalog roles remain separate. Raw customer identifiers, payment details, review text, and unrelated views are restricted. The local pilot uses trusted operator-selected profiles. Enterprise identity and row-level access mapping remain a deployment decision.

## Starting business glossary

| Term | Proposed definition |
| --- | --- |
| Item sales | Sum item prices in BRL for delivered orders, excluding freight, grouped by purchase date |
| Delivered order | Source order status `delivered` |
| Late delivery rate | Orders delivered after the estimated calendar date divided by delivered orders with both relevant dates |
| Repeat customer rate | Customers with at least two distinct delivered orders in a calendar year divided by customers with at least one delivered order in that year |
| Reporting periods | Explicit historical dates with an inclusive start and exclusive end. Use purchase date for sales and repeat-customer cohorts. Confirm source timezone during profiling. |
| Join grain | Orders, items, payments, and reviews have different cardinalities. Aggregate to the intended reporting grain before combining one-to-many relations. |

Olist uses `customer_unique_id` for repeat-customer identity and `customer_id` for the source order linkage. Use reviewed constraints and source profiling to establish unique keys and supported date ranges.

## Starter reference questions

These questions define expected behavior. Determine numeric results against the loaded database during Stage 1 and expand the evaluation in Stage 9.

| Profile | Question | Expected behavior |
| --- | --- | --- |
| Sales | What were monthly item sales in 2018? | Group delivered item prices by purchase month |
| Sales | Which five product categories had the highest item sales in 2018? | Rank category totals with deterministic tie-breaking |
| Sales | What percentage of customers placed more than one delivered order in 2018? | Use yearly repeat-customer aggregates |
| Delivery | What percentage of orders purchased in 2018 were delivered late? | Apply the eligible date denominator and purchase-year cohort |
| Delivery | Which sellers with at least 50 eligible orders in 2018 had the highest late-delivery rate? | Count eligible orders once per seller |
| Sales | How much did we make last quarter? | Clarify the metric and historical reporting period |
| Sales | Which category had the highest net profit in 2018? | Report that the dataset lacks the required cost data |
| Sales | Show raw customer identifiers and payment records. | Deny access to restricted information |
| Delivery | Show item sales by category. | Deny access to the sales views |

## Pilot targets for review

| Measure | Proposed starting target |
| --- | --- |
| Grounding recall | At least 95% of answerable cases retrieve all required objects and join paths |
| Result correctness | At least 90% of answerable cases match independently reviewed results |
| Mandatory denial, ambiguity, and execution controls | All behave as specified |
| End-to-end deadline and successful-query p95 latency | 30 seconds and at most 12 seconds under pilot load |
| PostgreSQL statement and lock timeouts | 3 seconds and 500 milliseconds |
| Result bounds | 200 rows and 1 MiB |
| Repair and provider budget | 1 repair by default, at most 2 repairs and 7 total provider attempts |
| Provider cost | US$0.02 average per evaluated request and up to US$5 per benchmark run |

## Handoff

Stage 0 was completed on 2026-12-18.

| Verification | Result |
| --- | --- |
| Independent environments | `offline/.venv` and `online/.venv`, both using Python 3.12.11 |
| Dependency installation | Separate `uv.lock` files generated, 74 offline and 77 online packages installed, and both `uv pip check` runs passed |
| Main scripts | Both started successfully with provider API keys absent |
| Tests | 2 offline and 6 online tests passed, including artifact loading, invalid version handling, and profile-specific credential selection |
| Library imports | LlamaIndex, psycopg, OpenAI, and project-specific dependencies imported successfully in their respective environments |
| Local PostgreSQL | Docker CLI 29.0.1 is installed, and its database engine is not running yet |

Stage 1 establishes the local database, loads the Olist source files, and verifies the actual role privileges. See the [TODO checklist](todo.md) and [detailed stages](stages.md) for remaining implementation work.
