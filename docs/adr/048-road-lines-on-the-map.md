# ADR-048: Road-following lines on the maps

Date: 2026-11-30 · Status: Accepted (optional, built to be removable) · Builds on [ADR-040](040-real-road-distances-plug-and-play.md), [ADR-019](019-engine-never-sees-customer-details.md)

## Context
ADR-040 made distances and travel times use real roads when `ROAD_PROVIDER_URL` is set, but the maps still joined a technician's stops with straight lines, which looked wrong beside road-based times.

## Decision
- `POST /api/routes/road/` (dispatchers only, throttled to 60 a minute) takes 2 to 25 `[lat, lng]` points in visit order and returns `{"line": [[lat, lng], ...]}` following the roads, or `{"line": null}`. It asks the routing server once per line (`overview=simplified`, GeoJSON), through `roads.osrm.route_geometry`.
- Only coordinates leave the system: no names, addresses or job ids (ADR-019).
- Answers are cached for a week (the same stops give the same line); after any failure the routing server is left alone for a minute, so a dead server costs one short timeout, not one per line. The cache is Django's, shared by workers in production.
- On the plan map and the jobs map each route is drawn by `RoadPolyline`: first the straight line (an estimate), then, if a road line arrives, a line along the roads. With no `ROAD_PROVIDER_URL`, an error, or an odd answer, the straight line simply stays. **Update (ADR-049):** lines are always solid; the dashed fallback was dropped.
- Removing it: delete `api/road_views.py`, its URL and throttle rate, `route_geometry`, and use `Polyline` again in `PlanMap.tsx` and `JobsMap.tsx`.

## Not done
- Not tried against a live routing server: the sandbox has no network. Tests inject the server's answer, including odd and failing ones.
- The line is the road path only; travel times on the cards still come from the distance provider (ADR-040).
- A route over 25 stops stays a straight line.
