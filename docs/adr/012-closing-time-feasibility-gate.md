# ADR-012: Arrival before closing time is the hard time gate

## Context
Overlapping rules (minutes of capacity, job counts, closing time) made
feasibility ambiguous and hard to test.

## Decision
For time, one hard rule: `estimated_arrival <= shift_end`. A technician may start
a job before closing and finish after it, but may not start a new job after
closing. Job durations only feed the estimated arrival. The gate compares
timezone-aware date-times built from the organization's clock, so daylight saving
never reaches the engine.

Skills, availability and the daily job limit
([ADR-022](022-daily-limit-is-a-hard-cap.md)) are separate filters.

## How we got here
The daily job limit began as a soft preference. A soft number was invisible to the
business, so it became a hard limit for planned work (ADR-022). Closing time
remains the only time-based gate.

## Alternatives considered
- **A separate capacity-in-minutes filter plus closing time**: two time gates,
  harder to test.

## Trade-offs
- Technicians may sometimes work past closing; it is visible in the plan.
- The daily limit is set per organization. Travel speed, the 60 minute urgent
  buffer and the 30 minute at-risk threshold are shared defaults in code, a time
  shortcut that avoided a migration. Per-organization settings are the next step.
