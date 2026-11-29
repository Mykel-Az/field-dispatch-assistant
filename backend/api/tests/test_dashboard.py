"""GET /dashboard/: the day at a glance."""

import datetime

import pytest

from api.models import JobPriority, JobStatus

from .conftest import Role, client_for, make_job, make_user, technician_of

DAY = datetime.date(2026, 11, 2)
URL = f"/api/dashboard/?date={DAY.isoformat()}"


def when(day, hour=9):
    return datetime.datetime.combine(day, datetime.time(hour), datetime.UTC)


def job(org, day=DAY, **fields):
    return make_job(
        org,
        scheduled_date=day,
        slot_start=when(day),
        slot_end=when(day, 11),
        **fields,
    )


@pytest.fixture
def tech(org_a):
    return technician_of(make_user(org_a, Role.TECHNICIAN, "t@x.example"))


def test_an_empty_day_is_all_zeros(dispatcher_a):
    body = client_for(dispatcher_a).get(URL).json()
    assert body["total"] == 0 and body["urgent_waiting"] == 0
    assert all(n == 0 for n in body["counts"].values())
    assert body["attention"] == []
    assert [d["jobs"] for d in body["week"]] == [0] * 7
    assert body["week"][0]["date"] == "2026-11-02"


def test_it_counts_the_days_jobs_by_status(org_a, dispatcher_a, tech):
    job(org_a)
    job(org_a)
    job(org_a, status=JobStatus.ASSIGNED, technician=tech, sequence_position=1)
    job(org_a, status=JobStatus.COMPLETED, technician=tech, sequence_position=2)
    job(org_a, day=DAY + datetime.timedelta(days=1))  # another day: not counted
    body = client_for(dispatcher_a).get(URL).json()
    assert body["total"] == 4
    assert body["counts"]["unassigned"] == 2
    assert body["counts"]["assigned"] == 1
    assert body["counts"]["completed"] == 1


def test_it_shows_each_technicians_load_with_minutes_and_finished(
    org_a, dispatcher_a, tech
):
    job(
        org_a,
        status=JobStatus.ASSIGNED,
        technician=tech,
        sequence_position=1,
        estimated_duration_minutes=60,
    )
    job(
        org_a,
        status=JobStatus.COMPLETED,
        technician=tech,
        sequence_position=2,
        estimated_duration_minutes=45,
    )
    job(
        org_a,
        status=JobStatus.ASSIGNED,
        technician=tech,
        sequence_position=3,
        estimated_duration_minutes=30,
    )
    idle = technician_of(make_user(org_a, Role.TECHNICIAN, "idle@x.example"))
    rows = {t["id"]: t for t in client_for(dispatcher_a).get(URL).json()["technicians"]}
    assert (rows[tech.pk]["jobs"], rows[tech.pk]["done"], rows[tech.pk]["minutes"]) == (
        3,
        1,
        135,
    )
    assert (rows[idle.pk]["jobs"], rows[idle.pk]["minutes"]) == (0, 0)


def test_it_lists_what_needs_a_look_urgent_first_then_by_status(
    org_a, dispatcher_a, tech
):
    normal = job(org_a, title="Normal wait")
    urgent = job(org_a, title="Urgent wait", priority=JobPriority.HIGH)
    broken = job(
        org_a,
        title="Could not finish",
        status=JobStatus.INCOMPLETE,
        technician=tech,
        sequence_position=1,
    )
    job(
        org_a,
        title="Fine",
        status=JobStatus.COMPLETED,
        technician=tech,
        sequence_position=2,
    )
    body = client_for(dispatcher_a).get(URL).json()
    assert [a["id"] for a in body["attention"]] == [urgent.pk, normal.pk, broken.pk]
    assert body["urgent_waiting"] == 1


def test_the_attention_list_is_capped(org_a, dispatcher_a):
    for _ in range(10):
        job(org_a)
    assert len(client_for(dispatcher_a).get(URL).json()["attention"]) == 8


def test_the_week_counts_each_day_and_what_is_still_unassigned(
    org_a, dispatcher_a, tech
):
    job(org_a)
    job(org_a, day=DAY + datetime.timedelta(days=2))
    job(
        org_a,
        day=DAY + datetime.timedelta(days=2),
        status=JobStatus.ASSIGNED,
        technician=tech,
        sequence_position=1,
    )
    job(org_a, day=DAY + datetime.timedelta(days=9))  # past the week
    week = client_for(dispatcher_a).get(URL).json()["week"]
    assert [(d["jobs"], d["unassigned"]) for d in week] == [
        (1, 1),
        (0, 0),
        (2, 1),
        (0, 0),
        (0, 0),
        (0, 0),
        (0, 0),
    ]


def test_another_organizations_jobs_and_technicians_are_invisible(
    org_a, org_b, dispatcher_a
):
    job(org_b)
    technician_of(make_user(org_b, Role.TECHNICIAN, "other@x.example"))
    body = client_for(dispatcher_a).get(URL).json()
    assert body["total"] == 0 and body["technicians"] == []


def test_only_dispatchers_may_look(org_a):
    technician = make_user(org_a, Role.TECHNICIAN, "tt@x.example")
    assert client_for(technician).get(URL).status_code == 403
    from rest_framework.test import APIClient

    assert APIClient().get(URL).status_code in (401, 403)


def test_the_week_strip_can_start_on_another_day_than_the_one_on_view(
    org_a, dispatcher_a
):
    job(org_a, day=DAY + datetime.timedelta(days=1))
    url = f"/api/dashboard/?date={(DAY + datetime.timedelta(days=2)).isoformat()}&week_from={DAY.isoformat()}"
    body = client_for(dispatcher_a).get(url).json()
    assert body["date"] == "2026-11-04"  # the day on view
    days = [d["date"] for d in body["week"]]
    assert (days[0], days[-1]) == ("2026-11-02", "2026-11-08")  # the strip did not move
    assert body["week"][1]["jobs"] == 1


def test_a_bad_week_from_is_refused(dispatcher_a):
    response = client_for(dispatcher_a).get("/api/dashboard/?week_from=soon")
    assert response.status_code == 400
