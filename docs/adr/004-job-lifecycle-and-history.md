# ADR-004: Explicit job lifecycle with append-only history

## Context
Dispatching, replanning, the technician page and the audit trail all depend on a
precise definition of what state a job is in and what can happen next.

## Decision
Six statuses, with a transition table (State pattern):

| From | May move to |
|---|---|
| Unassigned | Assigned, Canceled |
| Assigned | Unassigned, Ongoing, Canceled |
| Ongoing | Completed, Incomplete |
| Incomplete | Unassigned, Canceled |
| Completed | nothing (terminal) |
| Canceled | nothing (terminal) |

- Incomplete and Canceled require a reason. Anything outside the table is
  refused.
- `JobStatusHistory` is append-only. Each status change adds a row. Each saved
  edit adds one row (`kind="edit"`, `changes` = `{field: [before, after]}`); a
  save that changes nothing adds nothing. Edit history can hold customer details
  and never reaches the engine ([ADR-019](019-engine-never-sees-customer-details.md)).
- Repeating an action answers 200 with the job as it is. A job in the wrong state
  answers 409 `illegal_transition`. Concurrent edits are caught by a `version`
  column (409).
- A partial unique index allows one Ongoing job per technician. A second Arrive
  is refused with 409 `another_job_ongoing`; the technician row is locked first,
  so two requests take turns.

## Who may move a job
Technician endpoints only touch the caller's own jobs; any other job answers 404
so ids are not revealed.

| Move | Who | Through |
|---|---|---|
| Unassigned → Assigned | dispatcher, or the planner on their behalf | `POST /jobs/{id}/assign/`, `/force-assign/`, `POST /schedule/generate/` |
| Assigned → Unassigned | dispatcher; the system on deactivation, plan again, bump or carry-over | `POST /jobs/{id}/unassign/` and those actions |
| Assigned → Ongoing | the assigned technician | `POST /technician/me/jobs/{id}/arrive/` |
| Ongoing → Completed | the technician, or a dispatcher closing it | `/complete/`, `POST /jobs/{id}/close/` |
| Ongoing → Incomplete | the technician, or a dispatcher closing it | `/incomplete/`, `/not-viable/`, `/close/` |
| Incomplete → Unassigned | dispatcher, or carry-over on the follow-up day | `POST /jobs/{id}/unassign/` |
| Unassigned, Assigned or Incomplete → Canceled | dispatcher, reason required | `POST /jobs/{id}/cancel/` |

## How we got here
1. The first model also had **Failed**, and Incomplete returned to the queue at
   once. Testing showed Incomplete lasted an instant, so nobody could see it, and
   Failed could not be reached. Failed was removed and Incomplete now waits
   ([ADR-043](043-incomplete-rests-no-failed-and-field-notifications.md)).
2. History first recorded status changes only, so edits to address, priority or
   window left no trace. Edit rows were added.
3. Follow-up days and dispatcher close came next
   ([ADR-049](049-follow-up-date-and-closing-ongoing-jobs.md)), then carry-over
   ([ADR-050](050-carry-over-of-unfinished-jobs.md)).

## Alternatives considered
- **Free-form status field**: invalid states become possible and the audit story
  disappears.
- **Event sourcing**: powerful, but far beyond what this project needs.

## Trade-offs
- More code up front (transition table, history writes). In return the rules are
  testable at the database and API level.
