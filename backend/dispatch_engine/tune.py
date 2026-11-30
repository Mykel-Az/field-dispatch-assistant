# backend/dispatch_engine/tune.py   (python -m dispatch_engine.tune)
import itertools
from types import MappingProxyType

from . import benchmark, scoring
from .scoring import WeightedStrategy, Weights


def evaluate(weights, seeds):
    original = scoring.STRATEGIES
    scoring.STRATEGIES = MappingProxyType(
        {**original, "balanced": WeightedStrategy(weights)}
    )
    t = {"late": 0, "late_min": 0, "miles": 0.0, "spread": 0, "unplaced": 0}
    try:
        for sc in benchmark.SCENARIOS:
            for seed in seeds:
                m, _ = benchmark.run_pair(sc, seed)
                t["late"] += m.sla_breaches
                t["late_min"] += m.late_minutes
                t["miles"] += m.travel_miles
                t["spread"] += m.workload_spread
                t["unplaced"] += m.unplaced
    finally:
        scoring.STRATEGIES = original
    return t


def key(t):  # unplaced is the guard, then lateness, then miles
    return (t["unplaced"], t["late_min"], t["miles"], t["spread"])


if __name__ == "__main__":
    tune, hold = range(40), range(100, 140)
    grid = [
        Weights(1.0, j, r) for j, r in itertools.product((5, 10, 15, 25), (20, 60, 120))
    ]
    rows = sorted(((evaluate(w, tune), w) for w in grid), key=lambda r: key(r[0]))
    for t, w in rows[:5]:
        print(w, t)
    best = rows[0][1]
    print("held-out best :", evaluate(best, hold))
    print("held-out base :", evaluate(scoring.BALANCED_WEIGHTS, hold))
