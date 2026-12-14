# Hosted Tier Backup Assumption: Daily Backups Are Not Included on Every Tier

Status: **complete**

Source mode: fixture. Synthetic frozen research corpus; not current web research.

The assumption that every hosted tier includes daily backups is contradicted by the current Example Cloud backup policy. Automatic daily backups apply only to the production tier; the entry tier requires customer-configured backups. This is synthetic frozen research (as_of 2026-12-01), not current web verification.

## Findings

- Current 2026-11-20 policy supersedes the 2024 blanket statement that every tier includes daily backups; a hosted deployment does not guarantee automatic backups on every tier. [^evidence-1]
- Production tier includes automatic daily backups managed by the platform. [^evidence-1]
- Entry tier requires customer-configured backups; the customer owns backup setup and restore readiness. [^evidence-1]
- Tiers beyond production and entry are not enumerated in the current policy, so their backup coverage is unknown and must not be assumed covered. [^evidence-1]
- The policy excerpt does not specify RPO/RTO values or restore procedures, so restore tradeoffs cannot be quantified. [^evidence-1]

## Recommendation

Treat the 'every tier includes daily backups' assumption as superseded. Choose the production tier if the team wants included automatic daily backups; choose the entry tier only with an explicit customer-configured backup and restore plan, and weigh any cost savings against that added burden. Confirm RPO/RTO and restore procedures before finalizing the tier. [^evidence-1]

## Assumptions

- The team is small, favors low operational overhead, and has not yet specified an RPO/RTO or restore procedure (task output assumption, not a source claim).
- All evidence derives from a synthetic frozen corpus as_of 2026-12-01; it reflects fixture data, not live sources.

## Gaps and limitations

- Tiers other than production and entry are not characterized in the policy, so their backup coverage is unknown.
- No RPO/RTO values or restore procedures are provided for either tier.
- The unavailable independent performance study could not be consulted.
- No current web verification was performed; the 2024 blanket backup claim is outdated relative to the 2026 policy.

## Sources and cited excerpts

[^evidence-1]: Example Cloud current tier-specific backup policy — <https://research.example/backups-current>. Published: 2026-11-20; retrieved: 2026-12-01T00:00:00+00:00. Exact excerpt: “The current policy supersedes the 2024 blanket backup statement. Automatic daily backups are included in the production tier, but the entry tier requires customer-configured backups. A hosted deployment does not guarantee automatic backups on every tier. Compare the selected tier and restore requirements before assuming operational savings.” (characters 0–342).
