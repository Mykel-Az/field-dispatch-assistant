# ADR-038: A real dashboard, and forms that say what is missing

Date: 2026-11-28 · Status: Accepted · Builds on ADR-030

## Context
The dashboard was a placeholder (an API check and a "Fetch skills" button). The
planner-vs-round-robin comparison sat on the plan page, which is about running the plan, not
about how the operation is doing. Separately, the new-job form did nothing visible when a
required field was empty: the dispatcher could not tell why Create "did not work".

## Decision
- **The dashboard is the dispatcher's first screen for a chosen day** (today by default, kept
  in the address so a link opens the same day): counts by status; the jobs that need a look;
  each technician's booked time; the next seven days with how many jobs still wait; and the
  planner-vs-round-robin comparison. One request (`GET /dashboard/`), read-only, tenant-scoped,
  refreshed every 30 s like the lists (ADR-009).
- **The 7-day strip stays still while you click inside it.** The first version started the
  strip on the chosen day, so every click shifted the days and the previous day vanished.
  The strip now has its own start (`week_from`), which moves only when you pick a day
  outside it (the date box, Today, a link).
- **The Team page adds members in a window**, like Technicians (ADR-036), instead of a form
  under the list.
- **The comparison moved from the plan page to the dashboard.** The plan page now links to it.
  The recorded multi-day benchmark in the design document is the same measure over four
  days; the dashboard shows it live for any day.
- **Forms check what they can themselves.** Each missing required field is marked red, has a
  message, the first one takes focus, and a line at the button names them all ("check Name,
  Problem and Address above"). The job, technician and add-user forms do this; server-side
  field errors go through the same marking. A skill missing in the closed "Set automatically"
  block opens the block.
- A hidden bug class closed: with the browser's own validation, a field the browser cannot
  focus (inside a closed block) made the button do nothing at all.

## Alternatives
- **Keep the comparison on the plan page and link from the dashboard.** Rejected by the
  user: the plan page is for planning.
- **Compute the dashboard in the browser from the job list.** Rejected: the list is paged and
  would need many calls; counts belong to the database.
- **Browser validation bubbles.** Rejected: not styled, not summarised, silent when the field
  is hidden.

## Trade-offs
- The dashboard shows one day plus a week strip; no history or trends. **TIME.** Full
  fidelity: on-time rate over weeks, jobs per technician over time.
- "Booked minutes" is the job's estimated duration, not travel or actuals.
- Login, register and organization forms keep their existing checks.
