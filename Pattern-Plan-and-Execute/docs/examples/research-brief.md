# Hosted vs. Self-Hosted Vector Search for a Small Python Team

Status: **complete**

Source mode: fixture. Synthetic frozen research corpus; not current web research.

This brief is a synthetic frozen research fixture (as_of 2026-12-01), not current web verification. Accepting only the provided task outputs: hosted search offloads service operation, backups, and upgrades to the provider while the team retains control of indexes, access policies, and retention; automatic backups apply only on the production tier. Self-hosting gives full region and infrastructure control but transfers backups, restores, upgrades, monitoring, and capacity planning to the team. Neither dollar pricing, benchmarks, nor measured downtime are verifiable in the corpus, and the independent performance study is unavailable. Recommendation: default to hosted (production tier or self-configured backups on entry tier), adopting self-hosting only with explicit operational ownership and a completed migration/restore/rollback checklist.

## Findings

- Provider-operated scope: Example Cloud operates the vector search service, backups, and software upgrades; customers still choose indexes, access policies, and retention settings. [^evidence-1]
- Hosted backup caveat: the 2026 current tier-specific policy supersedes the 2024 blanket statement; automatic daily backups apply only to the production tier, and the entry tier requires customer-configured backups. [^evidence-2] [^evidence-3]
- Data control: hosted data resides in the customer's selected region but the provider operates the infrastructure; self-hosting gives the operator direct control over deployment region and infrastructure. [^evidence-1] [^evidence-5]
- Self-hosted operations: the team must operate backups, restores, upgrades, monitoring, and capacity planning, and should budget operational ownership before selecting self-hosting; a successful restore test is required before production migration. [^evidence-5]
- Security posture: TLS protects data in transit and credentials should be rotated with least privilege, but in-transit encryption does not establish protection at rest, and no compliance certification is provided for either deployment. [^evidence-4]
- Python upgrade burden: version two changes authentication configuration, retires the legacy health endpoint, and requires validating existing vector data after import; compatibility for every third-party Python library is not established. [^evidence-6]
- Migration discipline: inventory API compatibility, client versions, index settings, and export formats; rehearse export/import on staging; verify record counts and queries; run a restore test; keep a validated rollback path until acceptance checks pass. [^evidence-7]
- Cost traceability: hosted costs depend on stored vectors, provisioned capacity, query traffic, and possible egress with no dollar price given; self-hosted costs include compute, storage, network transfer, and staff time with no dollar figures. Neither side's cost is verifiable in the corpus. [^evidence-1] [^evidence-5]
- Derived judgment: neither benchmarks nor a measured downtime guarantee exist in the corpus, so performance and availability cannot be compared on evidence; the only comparably supported trade-off is operational effort and control, where hosted wins on effort and self-hosting wins on control. [^evidence-7] [^evidence-1] [^evidence-5]

## Recommendation

A small Python team should default to hosted vector search, selecting the production tier for automatic backups or configuring its own backups on the entry tier, and adopt self-hosting only if it explicitly budgets operational ownership and completes the documented migration, restore-test, and rollback steps. This recommendation rests on operational-effort evidence, not on pricing or benchmark comparisons. (Derived judgment from accepted outputs.) [^evidence-1] [^evidence-2] [^evidence-5] [^evidence-7]

## Assumptions

- The team is small, Python-centric, without dedicated operations staff, and values operational simplicity over maximal infrastructure control.
- All sources are a synthetic frozen fixture corpus (as_of 2026-12-01), not live web research; pricing and versions must be re-verified before commitment.

## Gaps and limitations

- No current dollar pricing for either hosted or self-hosted deployment exists in the corpus; cost comparison is qualitative only.
- No benchmarks or performance measurements exist, and the independent performance study at https://research.example/unavailable is marked unavailable; performance cannot be compared.
- No measured downtime or availability guarantee is present, so availability comparisons are unverified.
- Security claims are limited to in-transit encryption and credential hygiene; at-rest protection and compliance are not established for either deployment.
- Version-two compatibility with third-party Python libraries is not established.
- Rollback steps are described only at checklist level, with no procedural detail or measured rollback time.

## Sources and cited excerpts

[^evidence-1]: Example Cloud hosted vector search operations — <https://research.example/hosted>. Published: 2026-11-01; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “Example Cloud operates the vector search service, backups, and software upgrades. Customers still choose indexes, access policies, and retention settings. Hosted service charges depend on stored vectors, provisioned capacity, and query traffic; this corpus does not provide a current dollar price. Data resides in the customer's selected region, but the provider operates the infrastructure. Network egress may add cost. Managed service reduces routine operational work; it does not remove customer responsibility for access control.” (characters 0–533).
[^evidence-2]: Example Cloud current tier-specific backup policy — <https://research.example/backups-current>. Published: 2026-11-20; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “The current policy supersedes the 2024 blanket backup statement. Automatic daily backups are included in the production tier, but the entry tier requires customer-configured backups. A hosted deployment does not guarantee automatic backups on every tier. Compare the selected tier and restore requirements before assuming operational savings.” (characters 0–342).
[^evidence-3]: Example Cloud legacy automatic backup policy — <https://research.example/backups-legacy>. Published: 2024-01-01; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “This historical policy stated that every hosted tier included automatic daily backups. It was written in 2024 and may be superseded. Verify current tier-specific backup policy before making a recommendation.” (characters 0–207).
[^evidence-4]: Example platform TLS and credentials guide — <https://research.example/tls>. Published: 2026-09-10; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “TLS protects data in transit when certificate validation is enabled. Rotate application credentials and grant only the permissions needed by the workload. Encryption in transit does not establish protection at rest. This guide does not provide a compliance certification or establish that a particular deployment is compliant.” (characters 0–326).
[^evidence-5]: Example Engine self-hosted deployment guide — <https://research.example/self-hosted>. Published: 2026-11-03; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “Self-hosting Example Engine gives the operator control over deployment region and infrastructure. The team must operate backups, restores, upgrades, monitoring, and capacity planning. Infrastructure cost includes compute, storage, network transfer, and staff time. A small Python team should budget operational ownership before selecting self-hosting. A successful restore test is required before production migration.” (characters 0–418).
[^evidence-6]: Example Engine version two release notes — <https://research.example/release>. Published: 2026-10-20; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “Version two changes the authentication configuration and retires the legacy health endpoint. Python clients must update authentication settings and use the documented readiness endpoint. Existing vector data must be validated after import. These release notes do not establish compatibility for every third-party Python library.” (characters 0–328).
[^evidence-7]: Example Engine migration and rollback checklist — <https://research.example/migration>. Published: 2026-10-15; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “Before migrating a Python service, inventory API compatibility, client versions, index settings, and data export formats. Rehearse export and import on a staging copy, verify record counts and representative queries, and run a restore test. Use a controlled cutover and keep a validated rollback path until acceptance checks pass. The corpus contains no measured downtime guarantee.” (characters 0–382).
