# ADR-010: Look ahead for appointment times; plan one day at a time

## Context
A customer should be able to hear the earliest suitable time, possibly days ahead,
without the planner becoming a multi-day optimizer.

## Decision
Planning is per day. A separate read-only lookup offers times for a new job over
the next 7 days by default (1 to 14), described in
[ADR-032](032-available-slots-for-a-new-job.md). Each job stores a
`scheduled_date`, which also supports a plain unique constraint on (technician,
date, stop number). Urgent jobs do not take an agreed slot.

## How we got here
1. The first decision was a one-week booking lookahead.
2. Under time pressure it was narrowed to today and tomorrow.
3. Once gap fitting existed ([ADR-027](027-new-jobs-fit-in-the-gaps-between-fixed-jobs.md)),
   the lookup could reuse it cheaply, so it was built with the week as default.
   It has an API endpoint but no screen.

## Alternatives considered
- **Joint multi-day route optimization**: much higher cost and risk, and outside
  the project's scope.

## Trade-offs
- Days are planned independently, so the weekly workload may be less balanced than
  a joint plan would give.
