# ADR-040: Real road distances, as an optional plug-in

Date: 2026-11-29 · Status: Accepted (TIME: built to be removable) · Builds on [ADR-006](006-haversine-distance-provider.md), [ADR-019](019-engine-never-sees-customer-details.md)

## Context
Travel time is straight-line distance times 1.3 over an assumed speed. That is a stated
estimate (`ROAD_FACTOR`). The engine already asks a `DistanceProvider` and does not know
how the answer is made, so road distances can replace the estimate by adding one class.

## Decision
1. `roads.osrm.RoadDistanceProvider` implements `DistanceProvider` against any
   OSRM-compatible server (`/route/v1/driving/lng,lat;lng,lat`).
2. **Off by default.** `ROAD_PROVIDER_URL` empty means straight line, exactly as before.
   `api/services/distance.get_distance_provider` is the only place that chooses.
3. **Never worse than the estimate.** Any failure (timeout, bad answer, no route, call
   budget of 400 per run used) answers that pair by straight line, and after a failure the
   network is left alone for 60 seconds, so a dead server costs one 2-second wait.
4. Answers are cached per pair for the run. Time from road miles uses the organization's
   speed setting and no road factor (the miles are already road miles).
5. The engine is untouched and still imports nothing outside the standard library.

## Alternatives considered
- Distance-matrix call per run (one request, all pairs): fewer calls, but needs the planner
  to ask for pairs in bulk. A later optimization, not needed for a plug-in.
- A paid map API: reliable, but needs a key and a budget.

## Trade-offs
- Job and technician coordinates leave the system to the routing server (ADR-019 covers
  names, phones and addresses, not coordinates). The public OSRM demo server is not for
  production use; use a self-hosted or keyed service.
- The call budget means a very large day may be partly straight line.
- **Not verified here:** a live call. Tested with an injected fetch only.
- Removal: delete `roads/`, `api/services/distance.py`, and restore `HaversineProvider`
  at the five call sites in `scheduling.py`.
