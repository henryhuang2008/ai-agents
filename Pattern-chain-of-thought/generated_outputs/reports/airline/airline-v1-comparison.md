# Synthetic Airline comparison — v1

> Demonstration on one frozen synthetic sample; this is not evidence that a method is generally superior.

**Case definition:** `docs/PLAN.md` · **Mock data:** `mock_data/airline/v1.json`
**Reference:** `generated_outputs/references/airline/v1.json`
**Question:** On which day did the focal cancellation rate diverge most, using shared-airport weighted comparison?

## Deterministic reference

```json
{
  "days": [
    {
      "date": "2026-07-01",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0335,
      "gap_percentage_points": 0.4665
    },
    {
      "date": "2026-07-02",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0501,
      "gap_percentage_points": 0.4499
    },
    {
      "date": "2026-07-03",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0517,
      "gap_percentage_points": 0.4483
    },
    {
      "date": "2026-07-04",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0335,
      "gap_percentage_points": 0.4665
    },
    {
      "date": "2026-07-05",
      "shared_airports": [
        "SEA",
        "SFO"
      ],
      "excluded_airports": [
        "LAX"
      ],
      "focal_counts": {
        "scheduled": 220,
        "cancelled": 12
      },
      "comparison_counts": {
        "scheduled": 364,
        "cancelled": 7
      },
      "focal_rate_pct": 5.4545,
      "weighted_comparison_rate_pct": 1.915,
      "gap_percentage_points": 3.5395
    },
    {
      "date": "2026-07-06",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 42
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 11.6667,
      "weighted_comparison_rate_pct": 2.0517,
      "gap_percentage_points": 9.615
    },
    {
      "date": "2026-07-07",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 18
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 5.0,
      "weighted_comparison_rate_pct": 2.0335,
      "gap_percentage_points": 2.9665
    },
    {
      "date": "2026-07-08",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0501,
      "gap_percentage_points": 0.4499
    },
    {
      "date": "2026-07-09",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0517,
      "gap_percentage_points": 0.4483
    },
    {
      "date": "2026-07-10",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0335,
      "gap_percentage_points": 0.4665
    },
    {
      "date": "2026-07-11",
      "shared_airports": [
        "LAX",
        "SEA",
        "SFO"
      ],
      "excluded_airports": [],
      "focal_counts": {
        "scheduled": 360,
        "cancelled": 9
      },
      "comparison_counts": {
        "scheduled": 585,
        "cancelled": 12
      },
      "focal_rate_pct": 2.5,
      "weighted_comparison_rate_pct": 2.0501,
      "gap_percentage_points": 0.4499
    }
  ],
  "largest_absolute_gap_days": [
    "2026-07-06"
  ],
  "largest_absolute_gap_pp": 9.615
}
```

## Method results

Run outcomes: **0 success**, **0 failed**, **0 abstained**, **0 limit reached**.

| Method | Status | Calls | Tools | Tokens (in/out) | Seconds | Score |
|---|---:|---:|---:|---:|---:|---|

No matching live run records are present yet. Run one or more methods to populate this comparison; the reference above was generated locally without credentials.

Rerunning a model can produce different answers even with the same frozen fixture. Reference calculations are deterministic and require no API credentials.
