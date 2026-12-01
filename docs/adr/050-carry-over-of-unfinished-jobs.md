# ADR-050: Carry-over of unfinished jobs

Date: 2026-12-01 · Status: Accepted · Builds on [ADR-049](049-follow-up-date-and-closing-ongoing-jobs.md)

## Context
A job nobody finished stayed on its old day, where neither the planner nor the dashboard's day view found it again.

## Decision
- `python manage.py carry_over_jobs` (a nightly GitHub Actions schedule; Render cron jobs are paid) runs `carry_over_organization` for each organization. "Today" is the **organization's** calendar day, never the server's (UTC). Running it twice, or late, changes nothing the second time.
- It moves onto today: Unassigned jobs whose day passed; Assigned jobs never started ("Not reached on 2 Nov", back to Unassigned, technician and stop released); Incomplete jobs whose follow-up day has come (back to Unassigned). "Can't be done" jobs have no day and wait for a person.
- An "any time that day" job takes the new day's opening hours as its window. Each move adds one to `carried_over_count` and writes a history row credited to "System".
- It does **not** move, and flags instead (`attention_reason`, listed under "Needs a look" with the reason): a job with an agreed time ("Missed its appointment"); a job whose address was edited since it was last planned or given a day; a job already moved 3 times; a flexible job when the organization has no opening hours.
- A person giving the job a new day (or time) resets the count and the flag. Assigning it also clears the flag.
- Deactivating a technician sends their Assigned jobs back to the queue **on the same day**, flagged "Technician deactivated".
- Requeuing an Incomplete job by hand puts it on its follow-up day, or today if that has passed.
- The dashboard (today view) also lists Assigned jobs from an earlier day as "Not reached on D", so the day after is still honest if the cron did not run.

## Not done
- No GPS or live position; the live map is a separate step.
- The `DATABASE_URL` secret must be added to the GitHub repository by hand (see deployment.md).
