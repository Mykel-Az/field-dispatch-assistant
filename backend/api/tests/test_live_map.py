"""GET /live/ (ADR-051): each technician's day from what they logged, not GPS."""

import datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from api.services import jobs as job_service

from .conftest import TOMORROW, Role, client_for, make_job, make_user, technician_of

DAY = datetime.date(2026, 11, 2)
URL = f"/api/live/?date={DAY.isoformat()}"


def when(day, hour=9):
    return datetime.datetime.combine(day, datetime.time(hour), datetime.UTC)


def planned(org, dispatcher, tech, position, title="Job", lat=30.2, day=DAY, **fields):
    job = make_job(
        org,
        title=title,
        lat=lat,
        scheduled_date=day,
        slot_start=when(day),
        slot_end=when(day, 17),
        **fields,
    )
    job = job_service.transition(job, "assigned", dispatcher, technician=tech)
    job.sequence_position = position
    job.save(update_fields=["sequence_position"])
    return job


@pytest.fixture
def tech_user(org_a):
    return make_user(org_a, Role.TECHNICIAN, "tech-live@example.com")


@pytest.fixture
def tech(tech_user):
    return technician_of(tech_user)


def get(user, url=URL):
    return client_for(user).get(url)


def test_a_day_with_no_planned_jobs_is_empty(dispatcher_a):
    body = get(dispatcher_a).json()
    assert body["technicians"] == [] and body["date"] == "2026-11-02"


def test_before_anything_happens_the_technician_is_at_the_office(
    org_a, dispatcher_a, tech
):
    org_a.lat, org_a.lng = 30.0, -97.0
    org_a.save()
    planned(org_a, dispatcher_a, tech, 2, "Second", lat=30.3)
    planned(org_a, dispatcher_a, tech, 1, "First", lat=30.2)
    body = get(dispatcher_a).json()
    mine = body["technicians"][0]
    assert [(s["title"], s["state"]) for s in mine["stops"]] == [
        ("First", "next"),
        ("Second", "todo"),
    ]
    assert mine["position"]["kind"] == "office" and mine["position"]["at"] is None
    assert (mine["position"]["lat"], mine["position"]["lng"]) == (30.0, -97.0)
    assert body["office"] == {"lat": 30.0, "lng": -97.0}


def test_without_an_office_there_is_no_position_yet(org_a, dispatcher_a, tech):
    planned(org_a, dispatcher_a, tech, 1)
    assert get(dispatcher_a).json()["technicians"][0]["position"] is None


def test_arriving_puts_the_technician_at_that_job(org_a, dispatcher_a, tech_user, tech):
    first = planned(org_a, dispatcher_a, tech, 1, "First", lat=30.2)
    planned(org_a, dispatcher_a, tech, 2, "Second", lat=30.3)
    job_service.arrive_job(job=first, technician=tech, actor=tech_user)
    mine = get(dispatcher_a).json()["technicians"][0]
    assert [(s["title"], s["state"]) for s in mine["stops"]] == [
        ("First", "ongoing"),
        ("Second", "next"),
    ]
    assert mine["position"]["label"] == "Arrived at First"
    assert mine["position"]["kind"] == "job" and mine["position"]["lat"] == 30.2
    assert mine["position"]["at"] is not None


def test_done_stops_come_in_the_order_they_were_done_not_planned(
    org_a, dispatcher_a, tech_user, tech
):
    a = planned(org_a, dispatcher_a, tech, 1, "A", lat=30.2)
    b = planned(org_a, dispatcher_a, tech, 2, "B", lat=30.3)
    planned(org_a, dispatcher_a, tech, 3, "C", lat=30.4)
    b = job_service.arrive_job(job=b, technician=tech, actor=tech_user)
    job_service.complete_job(job=b, technician=tech, actor=tech_user)
    a = job_service.arrive_job(job=a, technician=tech, actor=tech_user)
    mine = get(dispatcher_a).json()["technicians"][0]
    assert [(s["title"], s["state"]) for s in mine["stops"]] == [
        ("B", "done"),
        ("A", "ongoing"),
        ("C", "next"),
    ]
    assert mine["position"]["label"] == "Arrived at A"


def test_a_finished_job_is_where_the_technician_was_last_seen(
    org_a, dispatcher_a, tech_user, tech
):
    a = planned(org_a, dispatcher_a, tech, 1, "A", lat=30.2)
    planned(org_a, dispatcher_a, tech, 2, "B", lat=30.3)
    a = job_service.arrive_job(job=a, technician=tech, actor=tech_user)
    job_service.complete_job(job=a, technician=tech, actor=tech_user)
    mine = get(dispatcher_a).json()["technicians"][0]
    assert mine["position"]["label"] == "Finished A"
    assert mine["stops"][0]["state"] == "done" and mine["stops"][1]["state"] == "next"


def test_a_job_that_could_not_be_finished_stays_on_the_route_as_tried(
    org_a, dispatcher_a, tech_user, tech
):
    a = planned(org_a, dispatcher_a, tech, 1, "A")
    a = job_service.arrive_job(job=a, technician=tech, actor=tech_user)
    job_service.incomplete_job(
        job=a,
        technician=tech,
        actor=tech_user,
        reason="No part",
        follow_up_date=TOMORROW,
    )
    mine = get(dispatcher_a).json()["technicians"][0]
    assert mine["stops"][0]["state"] == "tried"
    assert mine["position"]["label"] == "Could not finish A"


def test_only_jobs_on_a_route_that_day_with_a_place_count(
    org_a, dispatcher_a, tech_user, tech
):
    planned(org_a, dispatcher_a, tech, 1, "Counts")
    planned(
        org_a, dispatcher_a, tech, 1, "Other day", day=DAY + datetime.timedelta(days=1)
    )
    planned(
        org_a, dispatcher_a, tech, 1, "Day before", day=DAY - datetime.timedelta(days=1)
    )
    make_job(org_a, title="Unassigned", scheduled_date=DAY)
    gone = planned(org_a, dispatcher_a, tech, 2, "Canceled")
    job_service.cancel_job(job=gone, actor=dispatcher_a, reason="No")
    no_place = planned(org_a, dispatcher_a, tech, 3, "Nowhere")
    type(no_place).objects.filter(pk=no_place.pk).update(lat=None, lng=None)
    titles = [s["title"] for s in get(dispatcher_a).json()["technicians"][0]["stops"]]
    assert titles == ["Counts"]


def test_each_technician_has_their_own_route(org_a, dispatcher_a, tech):
    other = technician_of(make_user(org_a, Role.TECHNICIAN, "other@example.com"))
    planned(org_a, dispatcher_a, tech, 1, "Mine")
    planned(org_a, dispatcher_a, other, 1, "Theirs")
    body = get(dispatcher_a).json()
    assert len(body["technicians"]) == 2
    assert {t["stops"][0]["title"] for t in body["technicians"]} == {"Mine", "Theirs"}


def test_another_organizations_technicians_are_not_shown(
    org_a, org_b, dispatcher_a, dispatcher_b, tech
):
    theirs = technician_of(make_user(org_b, Role.TECHNICIAN, "b@example.com"))
    planned(org_b, dispatcher_b, theirs, 1, "Secret")
    planned(org_a, dispatcher_a, tech, 1, "Mine")
    titles = [
        s["title"] for t in get(dispatcher_a).json()["technicians"] for s in t["stops"]
    ]
    assert titles == ["Mine"]


def test_a_technician_cannot_see_it(tech_user):
    assert get(tech_user).status_code == 403


def test_a_bad_date_is_400(dispatcher_a):
    assert get(dispatcher_a, "/api/live/?date=soon").status_code == 400


def test_the_default_day_is_today_on_the_organizations_clock(org_a, dispatcher_a, tech):
    from api.services.live_map import live_day

    now = datetime.datetime(2026, 11, 2, 23, 30, tzinfo=datetime.UTC)
    org_a.timezone = "Pacific/Auckland"  # already 3 Nov there
    org_a.save()
    planned(
        org_a, dispatcher_a, tech, 1, "Tomorrow in NZ", day=datetime.date(2026, 11, 3)
    )
    assert len(live_day(organization=org_a, now=now)["technicians"]) == 1
    assert live_day(organization=org_a, day=DAY, now=now)["technicians"] == []


def test_the_number_of_queries_does_not_grow_with_the_team(org_a, dispatcher_a, tech):
    client = client_for(dispatcher_a)
    planned(org_a, dispatcher_a, tech, 1, "Mine")
    client.get(URL)  # warm up: session, caches
    with CaptureQueriesContext(connection) as one:
        client.get(URL)
    for n in range(4):
        member = technician_of(make_user(org_a, Role.TECHNICIAN, f"m{n}@example.com"))
        planned(org_a, dispatcher_a, member, 1, f"J{n}")
    with CaptureQueriesContext(connection) as five:
        assert len(client.get(URL).json()["technicians"]) == 5
    assert len(five) == len(one)
