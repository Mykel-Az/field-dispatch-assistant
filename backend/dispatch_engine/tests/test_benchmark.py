"""The benchmark harness is deterministic, and the planner beats round-robin on lateness."""

from dispatch_engine.benchmark import SCENARIOS, build, report, run_pair, totals


def test_same_seed_gives_same_day():
    a = build(SCENARIOS[0], 3)
    b = build(SCENARIOS[0], 3)
    assert a == b


def test_same_seed_gives_same_numbers():
    assert run_pair(SCENARIOS[1], 2) == run_pair(SCENARIOS[1], 2)


def test_planner_is_later_than_round_robin_in_no_scenario():
    for scenario in SCENARIOS:
        ours, base = totals(scenario, 5)
        assert ours["late_min"] <= base["late_min"], scenario.name


def test_the_table_lists_every_scenario():
    table = report(2)
    for scenario in SCENARIOS:
        assert scenario.name in table
