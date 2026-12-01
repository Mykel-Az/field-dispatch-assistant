# ADR-003: Assign first, then sequence

## Context
Assignment decides *who* does a job; sequencing decides *in what order*. Jobs
also have appointment windows, so ordering by distance alone can break a
promised time.

## Decision
Two stages. ASSIGN gives jobs to technicians
([ADR-023](023-plan-in-deadline-order-and-never-late-by-choice.md)); SEQUENCE
then orders each technician's new jobs
([ADR-028](028-sequencing-nearest-next-never-later.md)).

A slot is the window agreed with the customer: the technician arrives inside it,
the job may run past `slot_end`, and `slot_end` is the deadline. The planner
never starts a job before `slot_start`. A job with no agreed time gets the
opening hours of its day as a movable window
([ADR-021](021-any-time-jobs.md)).

## How we got here
1. The first design sequenced with a slot check: nearest slot-feasible job next,
   starting from the job closest to the workstation.
2. The first planner version only planned in deadline order and did not fill
   gaps, to get a working plan early.
3. Gap filling around fixed jobs
   ([ADR-027](027-new-jobs-fit-in-the-gaps-between-fixed-jobs.md)) and a
   separate sequencing stage that can never make a day later (ADR-028) were then
   added. A local search over the order followed
   ([ADR-047](047-planner-tuning-local-search.md)).

## Alternatives considered
- **Order by distance only, then repair window violations**: repairs can cascade
  and are hard to explain.
- **Joint assign and sequence in one pass**: closer to optimal, but much harder
  to reason about, test and explain.

## Trade-offs
- Greedy, so it can miss better global orderings
  ([ADR-002](002-heuristic-over-optimal-solving.md)).
- "A technician's windows never overlap in the plan" is testable as a property.
