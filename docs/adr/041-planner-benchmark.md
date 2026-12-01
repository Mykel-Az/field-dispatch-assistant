# ADR-041: A measuring harness for the planner

## Context
Planner changes need a repeatable before and after comparison.

## Decision
`dispatch_engine/benchmark.py` runs the real pipeline (ASSIGN then SEQUENCE) over five
fixed, seeded scenarios (normal week, crowded day, urgent jobs, scarce skill, far apart)
and prints it beside the round-robin baseline: late arrivals, minutes late, driving miles,
workload spread and unplaced jobs. `python -m dispatch_engine.benchmark [--seeds N]`.
Same seed, same table, so any planner change is judged by a before and after table.

## Results before tuning (40 seeded days per scenario, sums)
| scenario | who | late | min late | miles | spread | unplaced | placed |
|---|---|---|---|---|---|---|---|
| normal week | planner | 23 | 1198 | 2646 | 87 | 6 | 474 |
| | round-robin | 120 | 15581 | 2809 | 127 | 0 | 480 |
| crowded day | planner | 101 | 4653 | 3681 | 59 | 46 | 674 |
| | round-robin | 319 | 56871 | 4250 | 139 | 0 | 720 |
| urgent jobs | planner | 38 | 1819 | 2552 | 91 | 10 | 470 |
| | round-robin | 123 | 17083 | 2753 | 135 | 0 | 480 |
| scarce skill | planner | 52 | 2750 | 2048 | 158 | 92 | 388 |
| | round-robin | 185 | 48681 | 2784 | 280 | 0 | 480 |
| far apart | planner | 54 | 3364 | 6851 | 58 | 30 | 330 |
| | round-robin | 146 | 32132 | 8418 | 103 | 0 | 360 |

## What it shows, and what it does not
- On these generated days the planner has fewer late arrivals, fewer minutes late
  and fewer miles than round-robin in every scenario.
- It leaves some jobs unplaced where round-robin places everything, often late. A
  change that cuts lateness by leaving more jobs out is not a win.
- Real demo days differ: the planner often drove more miles there, and one day was
  less late under round-robin ([ADR-030](030-before-after-metrics-against-round-robin.md)).
  The generator does not model existing jobs or real addresses.
- Synthetic data measures the algorithm, not the business.
- Tuning against this table is recorded in
  [ADR-047](047-planner-tuning-local-search.md).
