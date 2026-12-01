# ADR-006: Distance behind a DistanceProvider interface

## Context
Scoring and sequencing need distances and travel times. Road routing services add
cost, rate limits, network failures and flaky tests.

## Decision
The engine asks a `DistanceProvider` (Strategy) and never knows how the answer is
made. The default is great-circle (haversine) distance in miles, times a road
factor of 1.3, divided by speed (30 mph). The product is US only, hence miles.

## How we got here
1. The first version divided straight-line distance by speed. That made every job
   look on time, because roads are longer than straight lines, so the 1.3 road
   factor was added.
2. A real road provider was later added as an optional plug-in with straight line
   as the fallback ([ADR-040](040-real-road-distances-plug-and-play.md)). Only
   the new class and the one place that chooses a provider changed the behaviour.

## Alternatives considered
- **A routing service as the only source** (OSRM, Google, Mapbox): more accurate,
  but an external dependency on the critical path.
- **Precomputed road-distance matrix**: more to build and keep fresh.

## Trade-offs
- 30 mph and 1.3 are estimates, not measurements. This is a stated limitation
  whenever the road provider is off.
