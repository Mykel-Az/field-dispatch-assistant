# ADR-043: Incomplete rests until the dispatcher decides; no Failed; field notifications

## Context
Manual testing found that a technician who tapped "Couldn't finish" saw the job jump straight
back to Unassigned (Incomplete lasted one instant), so Incomplete could never be seen;
Failed and Canceled could not be reached; and dispatchers were not told when a technician
changed a job's status in the field.

## Decision
1. **Statuses are six:** Unassigned, Assigned, Ongoing, Completed, Incomplete, Canceled.
   **Failed is removed.** It was meant as a customer-side outcome (customer absent, refused,
   wrong address); that is a dispatcher's judgement, so it is expressed as Incomplete with a
   reason, and the dispatcher cancels the job if it is dead. A migration turned existing Failed jobs into Incomplete; old history rows were kept.
2. **Transitions:** Unassigned → Assigned | Canceled; Assigned → Unassigned | Ongoing |
   Canceled; Ongoing → Completed | Incomplete; **Incomplete → Unassigned | Canceled**.
   Completed and Canceled are terminal.
3. **Incomplete rests.** "Couldn't finish" is one transition (Ongoing → Incomplete, reason
   required, attempt count +1). The job keeps the technician who tried it, loses its stop in
   the route, and leaves that technician's day. It shows under "Needs a look" until it is carried over, or the dispatcher either **puts it back in the queue** (Incomplete → Unassigned, the planner
   can plan it again) or **cancels** it (reason required). Repeating the technician's tap
   is safe (200, nothing new written).
4. **"This job can't be done"** (technician, Ongoing only, reason required) is also an
   Incomplete, with the reason recorded as "Not viable: …". The dispatcher sees the
   difference in the notification and the history and decides (usually: cancel). A technician must also give a follow-up day for an
   ordinary Incomplete ([ADR-049](049-follow-up-date-and-closing-ongoing-jobs.md));
   on that day carry-over returns the job to the queue
   ([ADR-050](050-carry-over-of-unfinished-jobs.md)).
5. **Cancel** stays a dispatcher action, now reachable from Unassigned, Assigned and
   Incomplete jobs (the Cancel panel on the job page).
6. **Notifications** are the technician-made status changes (arrived, finished, could not
   finish, not viable) of the last 7 days, read straight from the append-only history, so
   there is no second store to keep in step. `GET /api/notifications/` returns them grouped
   by job (newest job first, newest change first) with an `unread` count; unread means newer
   than the dispatcher's own `notifications_seen_at`;
   `POST /api/notifications/read/` sets it. The top-bar bell shows a red dot while unread > 0,
   polls every 30 s (ADR-009), and opening it clears the dot but keeps the list.

## Trade-offs
- Technician "cannot be done" is not a separate status. It keeps the model small and the
  planner untouched; the cost is that "not viable" lives in the reason text.
- Read state is per dispatcher but one timestamp, not per notification: "mark all read".
- Notifications are pulled (30 s), not pushed. A push channel is not worth its cost here.

## User story and acceptance
**As a dispatcher, I want to be told when a technician changes a job's status in the field,
so that I can react (reassign, cancel, call the customer) without opening each job.**
- A bell in the top bar shows a red dot while there is something I have not seen.
- Opening it lists changes grouped by job: who did what, the reason if any, how long ago.
- Arrived, finished, could not finish and not viable each read differently.
- Opening the list clears the dot; new activity brings it back.
- Only my own organization's activity appears; technicians do not see the bell.
- Each job in the list links to the job.
