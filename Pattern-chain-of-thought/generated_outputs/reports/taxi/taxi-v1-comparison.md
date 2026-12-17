# Synthetic Taxi comparison — v1

> Demonstration on one frozen synthetic sample; this is not evidence that a method is generally superior.

**Case definition:** `docs/PLAN.md` · **Mock data:** `mock_data/taxi/v1.json`
**Reference:** `generated_outputs/references/taxi/v1.json`
**Question:** For 100 synthetic trips, how many recorded totals match the sum of components and which differ?

## Deterministic reference

```json
{
  "trip_count": 100,
  "match_count": 82,
  "mismatches": [
    {
      "trip_id": "T007",
      "difference_cents": 400
    },
    {
      "trip_id": "T011",
      "difference_cents": -200
    },
    {
      "trip_id": "T014",
      "difference_cents": 100
    },
    {
      "trip_id": "T022",
      "difference_cents": 400
    },
    {
      "trip_id": "T025",
      "difference_cents": -350
    },
    {
      "trip_id": "T031",
      "difference_cents": 400
    },
    {
      "trip_id": "T036",
      "difference_cents": -350
    },
    {
      "trip_id": "T043",
      "difference_cents": 250
    },
    {
      "trip_id": "T049",
      "difference_cents": -200
    },
    {
      "trip_id": "T058",
      "difference_cents": 100
    },
    {
      "trip_id": "T061",
      "difference_cents": -200
    },
    {
      "trip_id": "T066",
      "difference_cents": 100
    },
    {
      "trip_id": "T073",
      "difference_cents": -100
    },
    {
      "trip_id": "T079",
      "difference_cents": 100
    },
    {
      "trip_id": "T084",
      "difference_cents": -100
    },
    {
      "trip_id": "T091",
      "difference_cents": 400
    },
    {
      "trip_id": "T097",
      "difference_cents": 250
    },
    {
      "trip_id": "T099",
      "difference_cents": -200
    }
  ],
  "difference_sign": "recorded total minus fare component sum"
}
```

## Method results

Run outcomes: **0 success**, **0 failed**, **0 abstained**, **0 limit reached**.

| Method | Status | Calls | Tools | Tokens (in/out) | Seconds | Score |
|---|---:|---:|---:|---:|---:|---|

No matching live run records are present yet. Run one or more methods to populate this comparison; the reference above was generated locally without credentials.

Rerunning a model can produce different answers even with the same frozen fixture. Reference calculations are deterministic and require no API credentials.

Reference mismatch rows: **18**. Row accuracy is reported by the exact ID/sign comparison and missing/extra ID lists.
