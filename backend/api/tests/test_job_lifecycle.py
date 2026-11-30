"""The transition table is pure Python: these tests need no database."""

import itertools

import pytest

from dispatch_engine import lifecycle as lc

STATES = sorted(lc.TRANSITIONS)

ALLOWED = {
    (lc.UNASSIGNED, lc.ASSIGNED),
    (lc.UNASSIGNED, lc.CANCELED),
    (lc.ASSIGNED, lc.UNASSIGNED),
    (lc.ASSIGNED, lc.ONGOING),
    (lc.ASSIGNED, lc.CANCELED),
    (lc.ONGOING, lc.COMPLETED),
    (lc.ONGOING, lc.INCOMPLETE),
    (lc.INCOMPLETE, lc.UNASSIGNED),
    (lc.INCOMPLETE, lc.CANCELED),
}


@pytest.mark.parametrize(("src", "dst"), list(itertools.product(STATES, STATES)))
def test_every_status_pair_matches_the_adr(src, dst):  # invariant 10
    expected = (src, dst) in ALLOWED
    assert lc.JobLifecycleEngine.can_transition(src, dst) is expected
    if expected:
        lc.JobLifecycleEngine.check_transition(src, dst)
    else:
        with pytest.raises(lc.IllegalTransition):
            lc.JobLifecycleEngine.check_transition(src, dst)


def test_all_six_statuses_are_in_the_table():
    assert set(STATES) == {
        "unassigned", "assigned", "ongoing", "completed",
        "incomplete", "canceled",
    }  # fmt: skip


def test_terminal_statuses_have_no_way_out():  # invariant 8
    assert lc.TERMINAL == {lc.COMPLETED, lc.CANCELED}
    assert all(not lc.TRANSITIONS[s] for s in lc.TERMINAL)


def test_incomplete_waits_for_the_dispatcher():  # invariant 9, ADR-043
    assert lc.TRANSITIONS[lc.INCOMPLETE] == {lc.UNASSIGNED, lc.CANCELED}
