# ADR-002: Heuristic pipeline instead of optimal (ILP) solving

## Context
The core feature is planning a field-service day: which technician gets which
job, in what order, and what to do when the day changes. Dispatchers need to
understand and trust the result.

## Decision
A four-stage, deterministic pipeline in a pure module (`dispatch_engine/`):
FILTER (skills, availability, daily limit, closing time) → SCORE (lateness, travel, workload) → ASSIGN + SEQUENCE (nearest-next over real coordinates) → REPLAN (on disruption). Every assignment carries a plain-English explanation.

## Alternatives considered
- **ILP / constraint solver (e.g. OR-Tools VRP)**: can find better routes, but
  is hard to explain, harder to test deterministically, and a large
  dependency for a short solo project.
- **Naive round-robin**: trivial, but ignores skills, SLA and distance. Kept only as the comparison baseline ([ADR-030](030-before-after-metrics-against-round-robin.md)).

## Trade-offs
- Routes are not provably optimal. Mitigation: benchmark against round-robin (late arrivals, travel, workload spread, [ADR-041](041-planner-benchmark.md)) and document the gap.
- Determinism (same inputs + config + tie-break → same output) makes
  property-based testing practical (Hypothesis).
- True optimal solving is explicitly out of scope and documented as such.
