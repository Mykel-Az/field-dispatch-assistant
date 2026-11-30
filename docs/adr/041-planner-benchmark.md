# ADR-041: A measuring harness for the planner

Date: 2026-11-29 · Status: Accepted · Builds on [ADR-030](030-before-after-metrics-against-round-robin.md)

## Decision
`dispatch_engine/benchmark.py` runs the real pipeline (ASSIGN then SEQUENCE) over five
fixed, seeded scenarios (normal week, crowded day, urgent jobs, scarce skill, far apart)
and prints it beside the round-robin baseline: late arrivals, minutes late, driving miles,
workload spread and unplaced jobs. `python -m dispatch_engine.benchmark [--seeds N]`.
Same seed, same table, so any planner change is judged by a before and after table.

## Baseline (20 seeded days per scenario, sums)
| scenario | who | late | min late | miles | spread | unplaced |
|---|---|---|---|---|---|---|
| normal week | planner | 16 | 750 | 1297 | 41 | 2 |
| | round-robin | 65 | 8059 | 1402 | 60 | 0 |
| crowded day | planner | 52 | 2581 | 1790 | 30 | 23 |
| | round-robin | 165 | 30677 | 2156 | 75 | 0 |
| urgent jobs | planner | 25 | 1361 | 1327 | 47 | 7 |
| | round-robin | 70 | 10577 | 1397 | 78 | 0 |
| scarce skill | planner | 22 | 1121 | 1018 | 80 | 48 |
| | round-robin | 91 | 24729 | 1378 | 139 | 0 |
| far apart | planner | 30 | 1858 | 3417 | 29 | 17 |
| | round-robin | 75 | 18995 | 4314 | 56 | 0 |

## What it shows, and what it does not
- On these generated days the planner is later in no scenario, and drives fewer miles.
- The planner leaves jobs unplaced where round-robin places everything late. That is the
  trade: it refuses to send someone who cannot arrive in the window. It is the number to
  watch in any tuning (a change that cuts lateness by leaving more jobs out is not a win).
- It does **not** explain the real-data observations (more miles than round-robin on most
  days; round-robin less late on day 1). Those days have existing jobs, fixed commitments
  and real addresses the generator does not model, so they stay open items; a tuning change
  needs a before and after on this table and on the real days.
- Synthetic data: it measures the algorithm, not the business.


## 40 Seeded Days per Scenario (Sums over Days)

| scenario | who | late | min late | miles | spread | unplaced | placed |
|---|---|---|---|---|---|---|---|
| normal week | planner | 23 | 1198 | 2646 | 87 | 6 | 474 |
| | robin | 120 | 15581 | 2809 | 127 | 0 | 480 |
| crowded day | planner | 101 | 4653 | 3681 | 59 | 46 | 674 |
| | robin | 319 | 56871 | 4250 | 139 | 0 | 720 |
| urgent jobs | planner | 38 | 1819 | 2552 | 91 | 10 | 470 |
| | robin | 123 | 17083 | 2753 | 135 | 0 | 480 |
| scarce skill | planner | 52 | 2750 | 2048 | 158 | 92 | 388 |
| | robin | 185 | 48681 | 2784 | 280 | 0 | 480 |
| far apart | planner | 54 | 3364 | 6851 | 58 | 30 | 330 |
| | robin | 146 | 32132 | 8418 | 103 | 0 | 360 |