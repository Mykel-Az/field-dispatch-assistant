# ADR-049: Follow-up day on Incomplete jobs, and closing an Ongoing job

## Context
An Incomplete job had a reason but no promised day, so it sat in the list until someone remembered it. A technician who left a job Ongoing overnight (phone died, forgot) was also stuck: the database allows one Ongoing job per technician, and the job disappeared from their list the next day.

## Decision
- `Job.follow_up_date` (migration 0021). Required when a technician reports **Incomplete** (not in the past, on the organization's clock). **"Can't be done"** (not viable) has no day. Leaving Incomplete (requeued, canceled) clears it.
- A dispatcher can change the day: `POST /api/jobs/{id}/follow-up/` (needs `version`, one history edit row, same day = no change).
- A dispatcher can **close** an Ongoing job: `POST /api/jobs/{id}/close/` with outcome `completed` or `incomplete` (reason and day required; counts as an attempt). History reads "Closed by dispatcher". The technician can then start their next job.
- The technician's list always includes their own Ongoing job, whatever its day. The dashboard's "Needs a look" lists Ongoing jobs from an earlier day (today view only) with a one-line note ("Left ongoing since 29 Nov", "Follow-up day has passed").

## Related
Unfinished jobs are moved automatically by
[ADR-050](050-carry-over-of-unfinished-jobs.md).
