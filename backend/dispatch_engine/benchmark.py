"""A measuring harness for the planner (ADR-039). Standard library only.

Runs the real pipeline (ASSIGN then SEQUENCE) over fixed, seeded scenarios and prints it
beside the round-robin baseline: late arrivals, minutes late, driving miles, workload
spread and unplaced jobs. Same seed, same numbers, so a change to the planner can be
judged by a before and after table instead of by feel.

    python -m dispatch_engine.benchmark            # table for the current planner
    python -m dispatch_engine.benchmark --seeds 40 # more days per scenario
"""

import argparse
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .assignment import assign_jobs
from .clock import FixedClock
from .distance import DistanceProvider, HaversineProvider
from .metrics import PlanMetrics, measure, round_robin
from .sequencing import sequence_plan
from .types import JobView, Location, OrgConfig, Priority, TechView

DAY_OPEN = datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc)
CENTRE = Location(30.2672, -97.7431)
SKILLS = (1, 2, 3, 4)


@dataclass(frozen=True)
class Scenario:
    name: str
    technicians: int
    jobs: int
    spread_miles: float  # how far from the centre jobs and technicians are scattered
    urgent_share: float = 0.0
    skills_per_tech: int = 2
    window_hours: float = 2.0
    scarce_skill: bool = False  # one skill held by a single technician


SCENARIOS = (
    Scenario("normal week", technicians=4, jobs=12, spread_miles=6),
    Scenario("crowded day", technicians=4, jobs=18, spread_miles=6, window_hours=1.5),
    Scenario("urgent jobs", technicians=4, jobs=12, spread_miles=6, urgent_share=0.3),
    Scenario("scarce skill", technicians=4, jobs=12, spread_miles=6, scarce_skill=True),
    Scenario("far apart", technicians=3, jobs=9, spread_miles=25),
)


def _point(rng: random.Random, miles: float) -> Location:
    # one degree of latitude is about 69 miles; longitude shrinks with latitude (about 60 here)
    return Location(
        CENTRE.lat + rng.uniform(-miles, miles) / 69.0,
        CENTRE.lng + rng.uniform(-miles, miles) / 60.0,
    )


def build(
    scenario: Scenario, seed: int
) -> tuple[list[JobView], list[TechView], OrgConfig]:
    rng = random.Random(f"{scenario.name}/{seed}")
    techs = []
    for i in range(1, scenario.technicians + 1):
        skills = set(rng.sample(SKILLS, scenario.skills_per_tech))
        if scenario.scarce_skill:
            skills.discard(4)
            if i == 1:
                skills.add(4)
        spot = _point(rng, scenario.spread_miles / 2)
        techs.append(
            TechView(
                id=i,
                label=f"T{i}",
                skill_ids=frozenset(skills),
                shift_start=DAY_OPEN,
                shift_end=DAY_OPEN + timedelta(hours=9),
                is_available=True,
                free_at=DAY_OPEN,
                position=CENTRE,
                assigned_count=0,
                home=spot,
            )
        )
    held = set().union(*(t.skill_ids for t in techs))
    jobs = []
    for j in range(1, scenario.jobs + 1):
        skill = rng.choice(sorted(held))
        if scenario.scarce_skill and rng.random() < 0.4:
            skill = 4
        urgent = rng.random() < scenario.urgent_share
        start = DAY_OPEN + timedelta(minutes=30 * rng.randint(0, 12))
        jobs.append(
            JobView(
                id=j,
                label=f"J{j}",
                location=_point(rng, scenario.spread_miles),
                is_urgent=urgent,
                created_at=DAY_OPEN,
                slot_start=None if urgent else start,
                slot_end=None
                if urgent
                else start + timedelta(hours=scenario.window_hours),
                duration_minutes=rng.choice((45, 60, 90, 120)),
                acceptable_skill_ids=frozenset({skill}),
                priority=rng.choice(list(Priority)),
            )
        )
    config = OrgConfig(
        workstation=CENTRE,
        scoring_strategy="balanced",
        speed_mph=30.0,
        urgent_buffer_minutes=60.0,
        at_risk_minutes=30.0,
        max_jobs_per_tech_per_day=5,
    )
    return jobs, techs, config


def run_pair(
    scenario: Scenario,
    seed: int,
    distance: DistanceProvider | None = None,
    pipeline=None,
) -> tuple[PlanMetrics, PlanMetrics]:
    """(planner, round-robin) for one seeded day. `pipeline` lets an experiment swap the planner."""
    jobs, techs, config = build(scenario, seed)
    distance = distance or HaversineProvider(config.speed_mph)
    clock = FixedClock(DAY_OPEN)
    if pipeline is None:
        plan = assign_jobs(jobs, techs, config, distance, clock)
        plan = sequence_plan(plan, jobs, techs, config, distance, clock)
    else:
        plan = pipeline(jobs, techs, config, distance, clock)
    by_id = {j.id: j for j in jobs}
    routes = defaultdict(list)
    for a in plan.assignments:
        routes[a.technician_id].append(by_id[a.job_id])
    ours = measure(
        routes, techs, config, distance, DAY_OPEN, unplaced=len(plan.unassigned)
    )
    deal, left = round_robin(jobs, techs)
    base = measure(deal, techs, config, distance, DAY_OPEN, unplaced=len(left))
    return ours, base


def totals(
    scenario: Scenario, seeds: int, distance=None, pipeline=None
) -> tuple[dict, dict]:
    ours = {
        "late": 0,
        "late_min": 0,
        "miles": 0.0,
        "spread": 0,
        "unplaced": 0,
        "jobs": 0,
    }
    base = dict(ours)
    for seed in range(seeds):
        for acc, m in zip((ours, base), run_pair(scenario, seed, distance, pipeline)):
            acc["late"] += m.sla_breaches
            acc["late_min"] += m.late_minutes
            acc["miles"] += m.travel_miles
            acc["spread"] += m.workload_spread
            acc["unplaced"] += m.unplaced
            acc["jobs"] += m.jobs
    return ours, base


def report(seeds: int = 20, distance=None, pipeline=None) -> str:
    head = f"{'scenario':<14}{'who':<8}{'late':>6}{'min late':>10}{'miles':>8}{'spread':>8}{'unplaced':>10}{'placed':>8}"
    lines = [
        f"{seeds} seeded days per scenario (sums over days)",
        head,
        "-" * len(head),
    ]
    for sc in SCENARIOS:
        ours, base = totals(sc, seeds, distance, pipeline)
        for who, t in (("planner", ours), ("robin", base)):
            lines.append(
                f"{sc.name if who == 'planner' else '':<14}{who:<8}{t['late']:>6}{t['late_min']:>10}"
                f"{t['miles']:>8.0f}{t['spread']:>8}{t['unplaced']:>10}{t['jobs']:>8}"
            )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=20)
    print(report(parser.parse_args().seeds))
