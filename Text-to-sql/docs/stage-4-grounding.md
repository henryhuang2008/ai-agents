# Stage 4 — Online RAG grounding

The online project now loads the published LlamaIndex indexes, embeds user questions with Bailian, ranks approved reporting objects, and prepares a structured schema context for SQL generation. Its code and configuration remain independent of the offline project.

## Run a question

From `online/`, activate its own environment and run the normal entry point.

```powershell
python main.py
```

Editable defaults in `online/main.py` include the question, access profile (`sales` or `delivery`), `TOP_K = 3`, `CATALOG_MAX_AGE_SECONDS = 86400`, and `SHOW_CONTEXT = True`. The script displays the grounding status, ranked candidates, selected objects, embedding token usage, and the resulting authorized context. The provider configuration synchronized during Stage 3 is sufficient for this stage.

The 24-hour catalog freshness interval is a starting setting for local development. Run `offline/main.py` to publish an updated catalog/index version when artifacts expire, the schema changes, or embedding settings change.

## Retrieval and permissions

1. Read `data/catalog/active.json` once and pin the indexed version for the question. Verify the manifest checksum, artifact identity, profile context fingerprints, all persisted file checksums, freshness, preprocessing version, and LlamaIndex compatibility.
2. Confirm the selected profile's database login and actual PostgreSQL session identity. Inspect current structure and effective column privileges for the previously approved reporting objects in a read-only transaction. Withhold an object if an approved column is missing or revoked, or its structural fingerprint has changed.
3. Route known access-restricted, unsupported, or ambiguous questions through the appropriate explicit outcome before any embedding request.
4. Embed the question using the matching Bailian configuration. Reopen only the selected profile's persisted vector index and constrain the LlamaIndex retriever to node identifiers belonging to currently eligible objects before similarity search. Check vector dimensions and node-to-object mapping.
5. Rank candidates using semantic similarity, object-specific weighted keyword overlap, and reporting-grain coverage. Stage 9 evaluation refined the weights to 55%, 35%, and 10% respectively. Generic profile guidance is excluded from object-specific keyword scoring. Explicit grain exclusions filter conflicting grains, and closely ranked independent alternatives can enter context when the question does not identify a clear object. Expand unique approved join paths for relevant candidates and include bridge objects. Competing shortest join paths, or explicitly requested unrelated objects without a permitted relationship, can produce a clarification outcome.
6. Recheck current permissions and structural fingerprints after retrieval. Return only the selected objects and approved join information that remain permitted, along with their business definitions and applicable guidance.

The provider receives the question for embedding. Structural information, permission checks, ranking, and vector retrieval are local. The online adapter supports query embeddings, while catalog-document embedding and index publication belong to the offline project.

## Grounding outcomes

| Status | Meaning |
| --- | --- |
| `ready` | Authorized schema context available for generation |
| `clarification` | The metric, date, or relationship requires clarification |
| `unsupported` | The requested metric or subject has insufficient approved context |
| `denied` | The requested information falls outside the approved access profile |
| `index_unavailable` | The stored index is missing, stale, corrupt, or incompatible |
| `access_unavailable` | Current database identity or permissions could not be verified |
| `provider_failure` | The configured embedding request failed |
| `configuration_error` | The embedding configuration is incomplete or invalid |

A ready context carries the active indexed version, source metadata version, selected fully qualified objects, approved columns, grain, metric definitions, reviewed relationships, profile guidance, and a context fingerprint. Stage 5 consumes this structure for SQL proposals.

## Verification

Run the Stage 4 development reference suite from `online/`.

```powershell
python -m evaluation.grounding
```

The reference questions are in `online/evaluation/stage4-questions.json`, and the generated report is in `online/reports/stage4-grounding.json`. The held-out evaluation remains separate for Stage 9.

| Live development measure | Result |
| --- | ---: |
| Required-object recall for answerable questions | 7/7 (100%) |
| Matching clarification, denial, and unsupported outcomes | 5/5 |
| Total reference checks | 12/12 |
| Reported Bailian embedding tokens | 130 |

The two explicit access denials, known unsupported metric, and date clarification were handled without an embedding request. The unrelated question about the capital of France returned an insufficient-context outcome after retrieval. The sample `online/main.py` question retrieved `analytics.sales_items` and returned its approved item-sales definition, columns, and grain.

On 2026-12-18, all 18 online tests passed. They cover freshness and integrity failures, query-only provider behavior, changed schema and revoked-column filtering, pre-retrieval node allowlists, revocation between retrieval and context construction, bridge objects, and competing join paths. Live PostgreSQL verification also checked both actual analyst logins and a temporary isolated view whose column grant was revoked and whose fixture was then removed.
