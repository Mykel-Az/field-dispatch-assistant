# ADR-047: Planner tuning: the weights stay, a local search improves the order

Date: 2026-11-30 · Status: Accepted · Builds on [ADR-041](041-planner-benchmark.md), [ADR-028](028-sequencing-nearest-next-never-later.md)

## Method
One change at a time, judged on the ADR-041 benchmark (5 scenarios x 40 seeded days, sums). A change is accepted only if minutes late and unplaced jobs do not rise (a change that cuts lateness by leaving jobs out is not a win), and the others do not get meaningfully worse.

Baseline (40 days, all scenarios): 268 late arrivals, 13,784 minutes late, 17,778 miles, workload spread 453, 184 unplaced.

## Experiment 1: the "balanced" weights (rejected, no change)
A grid of 25 settings over per-job load weight (0, 5, 15, 30, 60) and tight-arrival risk weight (0, 30, 60, 120, 250), travel fixed at 1 per minute. The current setting (15, 60) is on a plateau: every setting lands within about 5% on minutes late (13,696 to 15,042), and the only one with fewer minutes late (load 0, risk 60: 13,696) leaves 10 more jobs unplaced (194 vs 184). Heavier load weights narrow the workload spread (434 at load 30 to 60) but cost more minutes late and more miles. No setting beats the current one on both lateness and unplaced, so the weights stay.

## Experiment 2: a local search over each technician's order (accepted)
After SEQUENCE (nearest-next, ADR-028), try reversing a stretch of the order and moving one stop to another position; take the first change that is strictly less late in total, or equally late and drives less; repeat until none is left. Deterministic (fixed trial order). Three guards, each needed:
- **Urgent first:** a change that puts an ordinary job ahead of an urgent one is rejected (the metric alone does not know about urgency).
- **Time runs forward:** a change that times a stop earlier than the one driven before it is rejected. Without this the gap rules produced an impossible order (a job "reached" at 09:02 by a technician who is only free at 11:00); an existing test caught it.
- **Size cap:** skipped above 12 new stops for one technician (about n-squared orders per pass); the daily limit is at most 10.

| 40 days, all scenarios | before | after |
|---|---|---|
| late arrivals | 268 | 255 |
| minutes late | 13,784 | 12,426 (-9.9%) |
| driving miles | 17,778 | 17,706 (-0.4%) |
| workload spread | 453 | 453 |
| unplaced | 184 | 184 |

Per scenario, minutes late fell in every one: normal week 1,198 to 1,181, crowded day 4,653 to 4,209, urgent jobs 1,819 to 1,710, scarce skill 2,750 to 2,343, far apart 3,364 to 2,983. Unplaced and spread are identical because the search only reorders: it never changes who does a job and never drops one.

## Not done
- Tightest-window-first assignment order: ADR-023 already plans in deadline order; not re-tested.
- The real seeded days (existing jobs, fixed commitments) were not re-measured. The benchmark has no existing jobs, so the gain there is expected to be smaller, never worse: a change is kept only if it is no later in total.
- Why the planner still has some late arrivals on the benchmark (it refuses lateness at assignment, but the generated days are crowded) is not investigated.
