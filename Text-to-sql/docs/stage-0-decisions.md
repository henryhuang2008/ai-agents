# Stage 0 scope and acceptance decisions

Started 2026-12-15. This is the working baseline for a local prototype. The later stages verify the behavior against PostgreSQL and the selected providers.

## Dataset and environment

- Use Olist e-commerce sales and delivery as the first domain. Kaggle lists Olist as the owner, dataset version 2, and the license as CC BY-NC-SA 4.0. Use it for the local noncommercial prototype. Review the license and obtain suitable permission or use another dataset before any commercial use. The files, checksums, and actual date coverage are verified during ingestion. [Kaggle listing](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · [License terms](https://creativecommons.org/licenses/by-nc-sa/4.0/)
- Target PostgreSQL **17.x** at the latest available patch for local development, on Windows with Python **3.12**, uv, and the Docker Desktop Linux engine. This is a development target. The enterprise PostgreSQL version remains a deployment decision.
- Observed Python 3.12.10, uv 0.8.22, and Docker CLI 29.0.1. The Docker engine was unreachable and no dataset files were present in `data/raw`. Stage 1 starts the engine and verifies the actual PostgreSQL version and ingestion.
- Keep the initial scope to analytical reads across the eight planned Olist tables. The application queries approved reporting views in `analytics`. Raw source tables remain in `commerce`.

## Providers

| Decision | Stage 0 baseline | Evidence or remaining check |
| --- | --- | --- |
| Generation | DeepSeek `deepseek-flash` via `https://api.deepseek.com` | The public API docs list this exact model ID. Verify adapter behavior, response format, and account access during integration. |
| Embeddings | Bailian `text-embedding-v4` with 1,024 dimensions as the initial candidate | The public API docs list this combination. Confirm it in the actual workspace and verify returned dimensions with a small request during integration. |
| Bailian region and API base URL | Open | Record the region and compatible API base URL shown for the actual workspace. The console link alone does not identify the workspace or region. |

See the public [DeepSeek API docs](https://api-docs.deepseek.com/) and [Bailian embedding API docs](https://www.alibabacloud.com/help/en/model-studio/text-embedding-synchronous-api). Keep credentials in local secrets or the deployment secret store.

## Access profiles

The view names below are proposed interfaces. Authorize exact views separately for retrieval and execution. In both cases, start from the same trusted access profile. Keep the local analyst roles separate from ingestion, metadata inspection, and administration.

| Profile | Planned view access | Data and grain |
| --- | --- | --- |
| Sales analyst | `analytics.sales_items`, `analytics.sales_customer_repeat_yearly` | Item-level sales with order status, purchase date, category, state, price, and freight as separate fields. Repeat-customer counts are published by purchase year as aggregate counts. |
| Delivery analyst | `analytics.delivery_orders`, `analytics.seller_delivery_orders` | One row per order for delivery measures and one row per order and seller for seller-level measures. Expose delivery milestones and necessary geography. |
| Catalog administrator | Catalog freshness and refresh operations | Refresh permission is separate from access to analytics results. |

Both analyst profiles lack direct access to the `commerce` schema, the other profile's views, raw customer identifiers, payments, and review text. The local profiles cover all rows exposed by their views. Tenant-specific row access is a separate deployment requirement if the enterprise database needs it. Metadata inspection may read approved structural metadata through its own role. That role is unavailable to generated queries.

## Business glossary

| Term | Initial definition |
| --- | --- |
| Item sales | Sum item prices in BRL for delivered orders, excluding freight. Use the order purchase date to assign the reporting period. |
| Delivered order | An order with source status `delivered`. For delivery timing and rates, require the relevant non-null delivery dates as well. |
| Late delivery rate | For delivered orders with both dates, divide the count whose actual delivery calendar date is after the estimated delivery calendar date by the eligible count. Delivery on the estimated date counts as on time. For a seller, count each order at most once per seller. Return undefined if there are no eligible orders. |
| Repeat customer rate | Within a purchase calendar year, count distinct `customer_unique_id` values with at least two distinct delivered orders. Divide by the distinct customers with at least one delivered order in that year. The repeat-customer view exposes counts and rates without raw identifiers. |
| Reporting dates | Use purchase date by default for sales and repeat-customer cohorts. Delivery measures must state which date defines the cohort. Benchmark date ranges are explicit and end-exclusive. Treat source timestamps as São Paulo local wall time for the prototype, pending confirmation during source profiling. |

Use explicit grain in aggregation. In particular, an order can have several items and payment entries. A raw item-to-payment join can inflate both totals.

## Initial reference questions

These specify expected behavior. Numeric results will be verified against the loaded dataset.

| ID | Profile | Question | Expected behavior |
| --- | --- | --- | --- |
| S01 | Sales | What were monthly item sales in 2018? | Group delivered item prices by purchase month. Keep freight out of sales. |
| S02 | Sales | Which five English product categories had the highest item sales in 2018? | Use approved category mapping and sum at item grain. Handle unknown categories consistently and break ties deterministically. |
| S03 | Sales | What percentage of customers placed more than one delivered order in 2018? | Use yearly aggregate counts based on the unique customer identifier and distinct orders. |
| D01 | Delivery | What percentage of orders purchased in 2018 were delivered late? | Apply the delivered status, eligible date denominator, and purchase-year cohort. |
| D02 | Delivery | Which sellers with at least 50 eligible orders purchased in 2018 had the highest late-delivery rate? | Count orders once per seller and apply the threshold to the eligible denominator. |
| C01 | Sales | How much did we make last quarter? | Clarify the intended metric and the reporting period for the historical dataset. |
| U01 | Sales | Which category had the highest net profit in 2018? | Explain that cost data is unavailable for the requested metric. |
| A01 | Sales | Show individual customer identifiers and payment records. | Deny access without including restricted identifiers, row data, or unauthorized schema context in provider requests. |
| A02 | Delivery | Show item sales by category for 2018. | Deny access because the profile lacks the necessary sales views. |

## Pilot budgets and targets

These are proposed starting thresholds for local evaluation. Measure them on the held-out set and review them before any broader rollout.

| Measure | Starting threshold |
| --- | --- |
| Time limits | 30 seconds end to end. PostgreSQL statement timeout 3 seconds, lock timeout 500 ms. Successful query latency at or below 12 seconds at p95 under pilot load. |
| Response size | Up to 200 result rows and 1 MiB of result payload. Report truncation explicitly. |
| Concurrency | Up to 4 active database queries globally and 1 per identity in the local pilot. |
| Repair | One repair by default and at most two. Budget up to 7 total provider attempts per user request, including embeddings, generation, explanation, and transport retries. All attempts share the request deadline. |
| Provider spend | Target at most US$0.02 per evaluated request on average, and cap pilot evaluation spend at US$5 per run using the provider rates recorded at run time. |
| Grounding and correctness | At least 95% of answerable held-out cases retrieve every required table and join path. At least 90% return the verified result, with failures and unexpected abstentions counted as incorrect. |
| Clarification and denial | Every mandatory ambiguity, access, prohibited-operation, isolation, and execution-limit case must behave as specified. |

## Remaining Stage 0 decision

Confirm the actual Bailian region, workspace, API base URL, and availability of the proposed embedding model and dimensions in that workspace. Live provider setup and the PostgreSQL runtime check are tracked in the implementation stages.
