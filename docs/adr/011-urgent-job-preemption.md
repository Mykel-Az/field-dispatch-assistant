# ADR-011: Urgent jobs are handled by a dispatcher's forced assignment

## Context
Emergencies cannot wait for the next planning run, but a technician's day may
already be full.

## Decision
The dispatcher, not the system, chooses a technician and force-assigns the urgent
job. Jobs that have not started may be bumped back to the queue to make room;
Ongoing jobs and other urgent jobs are never bumped. This is the one named
exception, besides an unavailable technician, to the rule that assigned jobs are
not disturbed. The rules are in
[ADR-029](029-force-assign-urgent-job-and-bump.md).

## How we got here
The first design bumped a job when the technician exceeded capacity and then
replanned the rest of the day automatically. The built version bumps only when it
gets the technician there sooner, shows a preview first, and leaves bumped jobs in
the queue for the dispatcher to plan, so no other job is moved unseen.

## Alternatives considered
- **Fully automatic urgent routing**: removes the human from a high-stakes
  decision and is harder to explain.
- **Never bump**: urgent jobs would wait or miss their deadline.

## Trade-offs
- Bumped customers need a new time; the history records why. If nothing can be
  bumped to arrive in time, that is a normal outcome with a warning, not an error.
- Only dispatchers and head dispatchers may do this, and only within their own
  organization.
