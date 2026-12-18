# Stage 3 — Bailian embeddings and offline index publication

The offline project builds profile-specific LlamaIndex vector indexes from the approved metadata prepared in Stage 2. Each index stores the embedding vectors, stable document identifiers, approved text, and the relationship between the document and its catalog object.

## Verified provider configuration

The configured Bailian key was successfully tested using two short synthetic inputs. Both returned valid 1,024-dimensional vectors.

| Setting | Verified value |
| --- | --- |
| API base URL | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| Region | `cn-beijing` |
| Model | `text-embedding-v4` |
| Dimensions | 1,024 |
| Workspace ID | Optional with this verified regional endpoint |
| Request timeout | 15 seconds |
| Maximum transport retries | 0 |
| Maximum embedding batch | 10 documents |
| Input limit | 4,096 UTF-8 bytes per document |

The user-supplied Bailian settings are synchronized in the ignored `offline/.env` and `online/.env` files, preserving the projects' existing database and other provider settings. The API key is omitted from published metadata, reports, and logs. The endpoint and model identity are recorded in the index manifest. DeepSeek is used in Stage 5.

## Run the offline build

From `offline/`, use the configured Python environment.

```powershell
python main.py
```

The current defaults in `offline/main.py` are `PREPARE_DATA = False`, `REFRESH_CATALOG = True`, `BUILD_INDEXES = True`, and `VERIFY_RETRIEVAL = True`.

The workflow refreshes the PostgreSQL metadata, runs an embedding smoke test, builds compatible profile indexes, and activates a complete version. It then reopens the published indexes and verifies retrieval with short business reference questions. When refreshing metadata only, set `BUILD_INDEXES = False`. Set `VERIFY_RETRIEVAL = False` to skip the optional synthetic retrieval queries on a routine offline build.

## Index construction and storage

`offline/indexing/bailian.py` contains the explicit Bailian adapter, including endpoint validation, controlled batching, response ordering, vector dimension checks, and sanitized provider errors. `offline/indexing/documents.py` prepares deterministic text containing approved object names, columns, business definitions, metrics, synonyms, and reviewed relationships. Each document has a stable object-linked identifier such as `analytics.sales_items#0`. Longer text is split by UTF-8 byte length.

`offline/indexing/publication.py` builds and verifies the LlamaIndex storage for each profile. The complete version is keyed by the prepared catalog version, embedding configuration, text preparation version, profile document fingerprints, and LlamaIndex version. The metadata refresh and index publication use the same PostgreSQL advisory lock.

```text
data/catalog/
├── prepared.json
├── prepared/<metadata-version>/
│   ├── catalog.json
│   └── manifest.json
├── active.json
└── versions/<indexed-version>/
    ├── catalog.json
    ├── manifest.json
    └── indexes/
        ├── sales/
        └── delivery/
```

The active pointer refers to an immutable complete indexed version. Its manifest records `source_catalog_version` separately from the indexed `catalog_version`. It also includes embedding configuration, profile document counts and identifiers, context fingerprints, preprocessing version, and checksums of the persisted files. The per-profile contexts preserve their source metadata version and fingerprint. Consumers use only their authorized profile index.

The builder checks stored documents and vector values after reopening their indexes. It validates the complete version and its checksums before atomically replacing `active.json`. A changed embedding configuration or prepared metadata creates a new version. Failed publication leaves the previous pointer available. An unchanged successful build reuses the existing indexes without embedding their document text again.

## Live indexing result

The first live build produced the following results.

| Profile | Approved objects | Embedded documents | First retrieval match |
| --- | ---: | ---: | --- |
| Sales | 2 | 2 | `analytics.sales_items` |
| Delivery | 2 | 2 | `analytics.seller_delivery_orders` |

The active version is selected by `data/catalog/active.json`. All four documents contain approved schema/business metadata. The first complete build and its smoke and retrieval tests reported 1,073 Bailian tokens. The synthetic retrieval results are Stage 3 connectivity and persistence checks. Stage 4 evaluates the online grounding workflow and Stage 9 measures held-out recall and result correctness.

On 2026-12-18, a separate Python process reopened and reused the identical active index version and manifest. Its smoke and retrieval checks reported 31 Bailian tokens, with no catalog-document re-embedding. All 11 stored artifact files passed checksum verification. The offline test suite passed 15 tests, including live PostgreSQL checks and simulated Bailian failure/compatibility checks. The online project's six tests passed, and its entry point opened the active catalog using the synchronized environment settings.
