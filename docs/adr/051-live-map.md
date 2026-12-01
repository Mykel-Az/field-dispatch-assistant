# ADR-051: Live map

Date: 2026-12-01 · Status: Accepted · Builds on [ADR-048](048-road-lines-on-the-map.md), [ADR-049](049-follow-up-date-and-closing-ongoing-jobs.md)

## Context
The dispatcher could see planned routes but not how the day was going.

## Decision
- A **Live** mode on the Map page (`/map?mode=live`), for today on the organization's clock, refreshed every 30 seconds (and on tab focus, as the other pages).
- `GET /api/live/?date=` (dispatchers only) returns, for each technician with a located job that day: their stops and the place of their last logged action. One query set for the whole team, no per-technician queries.
- **No GPS.** A technician's position is where they last arrived at, finished or reported a job, with the time and the job; at the start of the day it is the office. The page says so.
- Stops come in the order travelled (by arrival time), then the order still to go. States: done (tick), could not finish ("!"), ongoing (ring), next, still to do (hollow). Canceled and unassigned jobs are not on a route; technicians with no job that day are not shown.
- One colour per technician (the same as the plan map). The part travelled is a bright solid line and the part still to go is a darker, grayer solid line of the same colour. No dashed or dotted lines. With `ROAD_PROVIDER_URL` set both follow the roads (ADR-048).
- Click a technician (map or list) to highlight their route (others fade) and list their stops; a dropdown shows one technician only.

## Not done
- Real GPS positions: a separate story (needs the technician's phone to report, and consent).
- Other days: Live is today only; the Jobs mode still shows any day.
