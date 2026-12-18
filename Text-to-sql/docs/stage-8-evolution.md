# Stage 8 — Offline refresh and schema evolution

Run `offline/main.py` from `offline/` with `REFRESH_CATALOG = True` and `BUILD_INDEXES = True` after approved schema or business metadata changes. `PREPARE_DATA = False` keeps the existing source records in place. The current metadata and embedding configurations determine immutable version identities. Only fully written, checksum-verified indexes can replace the active pointer.

The online project pins and validates the active version, checks freshness (24 hours by default), and rechecks current PostgreSQL structure and access before retrieval, generation, and execution. An index configuration mismatch or stale artifact produces a clear offline refresh instruction. A permission or schema change can prevent a previously grounded SQL proposal from executing even while its older index still exists.

## Verified disposable fixture

`offline/migrations/fixtures/synthetic_seller_targets.sql` defines fictional seller identifiers, monthly targets, and two approved reporting views. These are isolated from the Olist data. The offline integration test creates a uniquely named temporary schema and separate temporary catalog/index directories. The online probe consumes the published fixture through its own Python environment and the standard artifact interface. It uses simulated embeddings and actual restricted analyst credentials.

The test verified the following sequence:

- Discovered the new source tables and views before any analyst grants existed. Grants alone did not expose the unapproved directory view.
- Approved the two reporting views and their reviewed seller-ID relationship. Online RAG discovered the synthetic target object and executed both a permitted target query and the exact approved join.
- Changed the simulated embedding dimensions, built a new isolated version, and verified that an online reader could still query the previous complete version during publication. A concurrent builder reused the newly published compatible version.
- Simulated index-build failure and verified preservation of the previous active pointer.
- Revoked reporting-view access and denied execution of a previously grounded proposal. Renamed a reporting column, added an internal source column, removed a foreign key, and verified catalog changes and stale-query denial.
- Dropped the reporting view, refreshed the catalog, verified the obsolete relationship was removed, and removed only the disposable test schema.

Run the isolated integration test from `offline/` when the local database and both environments are available:

```powershell
$env:OLIST_EVOLUTION_INTEGRATION = '1'
python -m pytest -q tests/test_schema_evolution.py -s
```

The test passed on PostgreSQL 17.12. The normal Olist data and active catalog were kept separate from the fixture.

## Recovery

If a catalog version is stale or unavailable, rerun the offline project. When changing Bailian models, dimensions, or endpoints, use compatible settings in both projects and rerun the offline build before submitting an online question. A failed build leaves the previous complete version available; current database permission checks still apply. For a renamed object or column, explicitly review the corresponding exposure policy, curated metric definitions, and join metadata before publishing its replacement.
