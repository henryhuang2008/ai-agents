# Stage 1 local PostgreSQL setup

Use this setup for the local noncommercial Olist prototype. It requires Python 3.12, uv, and a running Docker Desktop Linux engine. The PostgreSQL container listens on Windows loopback port 15432 by default. Set `OLIST_POSTGRES_PORT` in `.env` if another service uses that port.

## Start the database

From the project root, generate the local settings once and start PostgreSQL.

```powershell
python scripts/stage1.py init-env
uv sync --locked
docker compose up -d --wait
uv run --locked scripts/stage1.py bootstrap
```

The environment command creates distinct random PostgreSQL passwords in `.env` and refuses to overwrite an existing file. If you already maintain an environment file, merge the PostgreSQL settings from `.env.example` with your existing values. Supply distinct passwords for all five logins. The PostgreSQL image initializes its administrator password when it first creates the data directory, so preserve that password with the volume.

The bootstrap verifies PostgreSQL 17, applies the local schema and reporting views, and configures the following logins.

| Login | Responsibility |
| --- | --- |
| `olist_admin` | Local database owner and bootstrap |
| `olist_loader` | Read and replace the eight raw tables in `commerce` |
| `olist_catalog` | Read reporting view structure via PostgreSQL catalogs |
| `olist_sales` | Read the two approved sales reporting views |
| `olist_delivery` | Read the two approved delivery reporting views |

The catalog and analyst logins default to read-only transactions. Database grants restrict their access separately from that default. The approved views use two independent access profiles and do not contain raw customer identifiers, payment details, or review text. Stage 1 uses view privileges without tenant row policies.

Bailian and DeepSeek settings are reserved in the environment template for Stage 3. The database commands do not require either provider key.

## Load or reset the dataset

Download version 2 of [Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) into `data/raw/olist-v2.zip`, or pass the exact ZIP path using `--archive`. The downloaded archive used for the baseline has SHA-256 `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784`.

```powershell
Get-FileHash -Algorithm SHA256 data/raw/olist-v2.zip
uv run --locked scripts/stage1.py load
uv run --locked scripts/stage1.py verify
```

The loader reads the eight source CSVs directly from the ZIP. It stages and profiles keys, nulls, relationship gaps, and numeric precision before replacing the published tables in a single transaction. Running the load again resets those eight tables to the contents of the selected archive. A failed load leaves the previous snapshot in place. Keep this workflow on the dedicated local development database because a successful reload replaces any changes to the eight source tables.

The loader writes archive and file checksums, row counts, and purchase date coverage to `reports/olist-ingestion.json`. Kaggle also supplies a geolocation CSV outside the initial scope. The review table keeps a separate source-row identity so repeated review IDs are preserved. Category translations are optional and unmatched source categories remain available.

The verification command connects using the actual sales, delivery, and catalog credentials. It checks that permitted views return data, that reads and writes outside grants are denied, and that the restricted roles cannot create tables. It tests grant enforcement in read-write transactions as well as checking each login's default transaction mode.

## Verified baseline

On 2026-12-15, the local PostgreSQL 17.12 instance loaded **550,759 rows across eight tables**. The second load reproduced the identical reconciliation report. All staged source row counts matched the database, the enforced relationships had zero orphan rows, and the actual analyst and catalog logins passed verification.

| Observation | Result |
| --- | --- |
| Order purchase timestamp range | 2016-09-04 21:15:19 through 2018-10-17 17:30:18 in the source wall time |
| Reviews | 99,224 rows preserved, including 814 occurrences beyond the first occurrence of each review ID |
| Unmatched category translations | 13 product rows with a non-null category had no translation. The sales view keeps those products. |
| CSV encoding | The loader removes a leading UTF-8 byte-order mark for CSV parsing. Checksums cover the original bytes. |

`docker compose stop` stops PostgreSQL and preserves the dataset. Re-run the start command to resume.
