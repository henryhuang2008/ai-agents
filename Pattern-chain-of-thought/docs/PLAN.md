# Provider Cleanup Plan

Date: 2026-12-12
Authorization: the user's explicit request to remove the discontinued provider.

Retain the staged financial workflow and custom-question scripts. Support
DeepSeek by default and OpenAI optionally. Preserve source data, the original
DeepSeek experiment, other provider credentials, and the cumulative ledger.

1. Remove the discontinued provider from settings, API requests, and profiles.
2. Remove its environment variables, dedicated tests, generated outputs, and caches.
3. Select a new DeepSeek staged profile using existing recorded model rates.
4. Update docs without attributing removed runs to another provider.
5. Run offline tests, scoped lint/type checks, and safe configuration validation.
6. Verify provider references are absent and the ledger remains unchanged.

This is the existing project's authorized maintenance task. No new frontend,
CLI entry point, experiment, or additional model spending is introduced.

Completed: all six steps verified. The shared spending ledger was preserved.
