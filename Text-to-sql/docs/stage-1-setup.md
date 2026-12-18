# Stage 1 — Local PostgreSQL and Olist ingestion

The offline project owns the local database setup, source-data loading, profiling, and verification of the database roles used by both projects.

## Start the local database and load data

Use the version 2 archive of the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Its published license is CC BY-NC-SA 4.0. The local pilot uses the data for noncommercial development. Review the license before any other use.

Place the archive in `offline/data/raw/olist-v2.zip`. To download it again from the project root in PowerShell, use the versioned Kaggle download endpoint.

```powershell
New-Item -ItemType Directory -Force -Path offline/data/raw
Invoke-WebRequest -Uri 'https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce?datasetVersionNumber=2' -OutFile offline/data/raw/olist-v2.zip
Get-FileHash offline/data/raw/olist-v2.zip -Algorithm SHA256
```

The downloaded version 2 archive has SHA-256 `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784`.

Start Docker Desktop. To rerun Stage 1 after the catalog stage has been enabled, set `PREPARE_DATA = True` and `REFRESH_CATALOG = False` in `offline/main.py`. From `offline/`, activate the project's environment and run its normal entry point.

```powershell
uv sync --locked
.\.venv\Scripts\Activate.ps1
python main.py
```

Editable defaults in `offline/main.py` select the source archive, report path, local port, and database preparation. With `PREPARE_DATA = True`, each run provisions missing local credential settings, optionally starts the dedicated Docker Compose service, applies the migration, profiles and loads the archive, and checks the actual database roles. Set `START_POSTGRES = False` if the database is already running. A successful repeated load replaces the eight Olist source tables in the dedicated local database with the archive contents. A load failure before commit rolls back all table replacements.

## Database and credentials

Docker Compose uses the `text-to-sql-offline` project and a named PostgreSQL data volume. PostgreSQL 17 listens on Windows loopback port 15432 by default. The database is `commerce_analytics`, with source tables in `commerce` and the four approved reporting views in `analytics`.

The first run generates distinct random local database passwords and writes missing settings to the ignored environment files. It preserves existing provider configuration and refuses to use a mismatched or external DSN for the local load. The administrator password must be kept with this database volume.

| Login | Credential setting | Responsibility |
| --- | --- | --- |
| `olist_admin` | `OFFLINE_ADMIN_PASSWORD` | Initialize and manage the dedicated local database |
| `olist_loader` | `OFFLINE_INGEST_DSN` | Stage, read, and replace the eight dedicated source tables |
| `olist_catalog` | `OFFLINE_CATALOG_DSN` | Inspect PostgreSQL structural metadata |
| `olist_sales` | `ONLINE_SALES_DSN` | Query the approved sales views |
| `olist_delivery` | `ONLINE_DELIVERY_DSN` | Query the approved delivery views |

Administrative, ingestion, and catalog settings are in `offline/.env`. The two analyst DSNs are in `online/.env`. The online project receives restricted credentials. DeepSeek and Bailian configuration is deferred to provider integration.

## Data preparation and reconciliation

The migration at `offline/migrations/001_olist.sql` defines the source tables, constraints, indexes, and reporting views. `offline/ingestion/olist.py` reads CSVs directly from the archive. It builds temporary staging tables, checks nulls, unique keys, numeric scale, timestamp ranges, and foreign-key relationships before inserting into the published tables within one transaction.

| Source table | Primary key or source identity |
| --- | --- |
| `customers` | `customer_id` |
| `orders` | `order_id` |
| `order_items` | `(order_id, order_item_id)` |
| `products` | `product_id` |
| `sellers` | `seller_id` |
| `order_payments` | `(order_id, payment_sequential)` |
| `order_reviews` | Generated `source_row_id` preserving every source record |
| `category_translations` | `product_category_name` |

The optional geolocation CSV is outside the initial scope. Product category translations are optional lookups, and repeated review identifiers are retained. The loader records original file checksums and source observations in `offline/data/reports/olist-ingestion.json`, including reconciled loaded counts and the observed order-purchase date range. Generated data and reports remain outside version control.

## Access verification

The sales role can query `analytics.sales_items` and `analytics.sales_customer_repeat_yearly`. The delivery role can query `analytics.delivery_orders` and `analytics.seller_delivery_orders`. The catalog role can inspect view structures. Restricted-role verification checks populated permitted views, denied reads outside the access profile, denied DML and table creation, role defaults, and loader-specific privileges. The denied operations are tested inside read-write transactions to verify PostgreSQL grants independently of the default read-only setting.

Stop the database with `docker compose stop` from `offline/`. Restart it using `docker compose up -d --wait`. Both commands preserve the local data volume.

## Verified results

Stage 1 was verified on 2026-12-18 using PostgreSQL 17.12 in the dedicated `text-to-sql-offline` Compose container.

| Source table | Loaded rows |
| --- | ---: |
| `category_translations` | 71 |
| `customers` | 99,441 |
| `products` | 32,951 |
| `sellers` | 3,095 |
| `orders` | 99,441 |
| `order_items` | 112,650 |
| `order_payments` | 103,886 |
| `order_reviews` | 99,224 |
| **Total** | **550,759** |

- Source and loaded counts matched for every table, and the reconciliation report had the identical SHA-256 digest after a full repeated load.
- All primary keys had zero null and duplicate key rows. All enforced foreign-key relationships had zero orphans, and all checked numeric fields met their required scale.
- Order purchase timestamps ranged from 2016-09-04 21:15:19 through 2018-10-17 17:30:18 in the source wall time. The source timestamp timezone remains to be confirmed for deployment.
- All review rows were preserved, including 814 occurrences beyond the first occurrence of each review identifier. Thirteen product rows with a non-null category lacked a translation and remain included through the optional category join.
- The sales, delivery, catalog, and ingestion logins passed 8, 8, 10, and 3 denied-operation checks respectively, in addition to their expected access checks.
- Five starter business reference queries matched independently authored source-table queries when run through the approved views using the actual analyst logins.

The starter references use 2018 purchase dates and cover monthly delivered item sales, top five categories, repeat customers, late delivery rate, and the top ten seller late-delivery rates with at least 50 eligible orders. Their locally generated results are in `offline/data/reports/olist-reference-results.json`. These references support development and remain distinct from the held-out evaluation in Stage 9.

The PostgreSQL container remains running for Stage 2 catalog extraction.
