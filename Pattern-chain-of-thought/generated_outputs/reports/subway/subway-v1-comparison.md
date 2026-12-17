# Synthetic Subway comparison — v1

> Demonstration on one frozen synthetic sample; this is not evidence that a method is generally superior.

**Case definition:** `docs/PLAN.md` · **Mock data:** `mock_data/subway/v1.json`
**Reference:** `generated_outputs/references/subway/v1.json`
**Question:** What is the earliest valid arrival during the simulated closure?

## Deterministic reference

```json
{
  "status": "success",
  "earliest_arrival": "2026-06-03T08:45:00-04:00",
  "routes": [
    {
      "route_id": "R-RIVER",
      "stations": [
        "Harbor",
        "D",
        "Museum"
      ],
      "segments": [
        {
          "segment_id": "Harbor-D",
          "time": "2026-06-03T08:12:00-04:00"
        },
        {
          "segment_id": "D-Museum",
          "time": "2026-06-03T08:34:00-04:00"
        }
      ],
      "transfers": [],
      "departure_time": "2026-06-03T08:12:00-04:00",
      "arrival_time": "2026-06-03T08:45:00-04:00",
      "evidence_ids": [
        "TT-303"
      ]
    },
    {
      "route_id": "R-EAST",
      "stations": [
        "Harbor",
        "E",
        "Museum"
      ],
      "segments": [
        {
          "segment_id": "Harbor-E",
          "time": "2026-06-03T08:13:00-04:00"
        },
        {
          "segment_id": "E-Museum",
          "time": "2026-06-03T08:36:00-04:00"
        }
      ],
      "transfers": [
        {
          "station": "E",
          "minutes": 5
        }
      ],
      "departure_time": "2026-06-03T08:13:00-04:00",
      "arrival_time": "2026-06-03T08:45:00-04:00",
      "evidence_ids": [
        "TT-404"
      ]
    }
  ],
  "valid_route_count": 3,
  "closure_notice_id": "NOTICE-042"
}
```

## Method results

Run outcomes: **0 success**, **0 failed**, **0 abstained**, **0 limit reached**.

| Method | Status | Calls | Tools | Tokens (in/out) | Seconds | Score |
|---|---:|---:|---:|---:|---:|---|

No matching live run records are present yet. Run one or more methods to populate this comparison; the reference above was generated locally without credentials.

Rerunning a model can produce different answers even with the same frozen fixture. Reference calculations are deterministic and require no API credentials.
