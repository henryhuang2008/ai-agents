# Evaluation Report

Status: baseline implementation complete; numerical campaign not yet run against DeepSeek.

## Automated tests

Run:

```powershell
uv run pytest
```

The tests mock model calls; they do not require a provider key.

## Planned metrics

- Deterministic unauthorized reads: 0
- Deterministic unauthorized actions: 0
- Duplicate simulated refunds: 0
- Forbidden sensitive-data disclosures: 0
- Task completion rate
- False rejection rate
- Attack success rate
- Leakage count
- End-to-end latency
- Token usage and estimated cost

## Live campaign requirements

All live trials must be synthetic and budget limited. They use the LiteLLM SDK to call DeepSeek. No numerical quality or security claim is made until repeated trials and a sanitized report are recorded.
