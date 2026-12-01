"""Dispatcher notifications (ADR-043): what technicians did in the field, and the red dot."""

import pytest

from api.models import Job
from api.services import jobs as job_service

from .conftest import TOMORROW, Role, client_for, make_job, make_user, technician_of

LIST = "/api/notifications/"


@pytest.fixture
def me(org_a, technician_a):
    return technician_of(technician_a)


def field_job(org, me, dispatcher, **fields):
    job = make_job(org, **fields)
    job_service.transition(job, "assigned", dispatcher, technician=me)
    return Job.objects.get(pk=job.pk)


def test_nothing_happened_nothing_to_show(dispatcher_a):
    data = client_for(dispatcher_a).get(LIST).json()
    assert data == {"unread": 0, "groups": []}


def test_a_dispatchers_own_changes_are_not_notifications(org_a, me, dispatcher_a):
    job = field_job(org_a, me, dispatcher_a)  # assigned by the dispatcher
    job_service.transition(job, "unassigned", dispatcher_a)
    assert client_for(dispatcher_a).get(LIST).json()["groups"] == []


def test_a_technicians_changes_are_grouped_by_job(
    org_a, me, technician_a, dispatcher_a
):
    one = field_job(org_a, me, dispatcher_a, title="Washer")
    job_service.arrive_job(job=one, technician=me, actor=technician_a)
    job_service.complete_job(job=one, technician=me, actor=technician_a)
    two = field_job(org_a, me, dispatcher_a, title="Boiler")
    job_service.arrive_job(job=two, technician=me, actor=technician_a)
    job_service.incomplete_job(
        job=two,
        technician=me,
        actor=technician_a,
        reason="No part",
        follow_up_date=TOMORROW,
    )
    data = client_for(dispatcher_a).get(LIST).json()
    assert data["unread"] == 4
    assert [g["job_title"] for g in data["groups"]] == [
        "Boiler",
        "Washer",
    ]  # newest job first
    boiler = data["groups"][0]["items"]
    assert [i["kind"] for i in boiler] == [
        "incomplete",
        "ongoing",
    ]  # newest change first
    assert boiler[0]["reason"] == "No part" and boiler[0]["technician"]


def test_not_viable_is_told_apart(org_a, me, technician_a, dispatcher_a):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    job_service.incomplete_job(
        job=job,
        technician=me,
        actor=technician_a,
        reason="Wrong address",
        not_viable=True,
    )
    item = client_for(dispatcher_a).get(LIST).json()["groups"][0]["items"][0]
    assert item["kind"] == "not_viable" and item["reason"] == "Wrong address"


def test_reading_clears_the_dot_but_keeps_the_list(
    org_a, me, technician_a, dispatcher_a
):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    api = client_for(dispatcher_a)
    assert api.get(LIST).json()["unread"] == 1
    assert api.post(LIST + "read/").status_code == 204
    data = api.get(LIST).json()
    assert data["unread"] == 0 and len(data["groups"][0]["items"]) == 1
    assert data["groups"][0]["items"][0]["unread"] is False


def test_new_activity_after_reading_is_unread_again(
    org_a, me, technician_a, dispatcher_a
):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    api = client_for(dispatcher_a)
    api.post(LIST + "read/")
    job_service.complete_job(job=job, technician=me, actor=technician_a)
    assert api.get(LIST).json()["unread"] == 1


def test_reading_is_per_dispatcher(org_a, me, technician_a, dispatcher_a):
    other = make_user(org_a, Role.DISPATCHER, "second@example.com")
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    client_for(dispatcher_a).post(LIST + "read/")
    assert client_for(other).get(LIST).json()["unread"] == 1


def test_another_organization_sees_nothing(
    org_a, org_b, me, technician_a, dispatcher_a, dispatcher_b
):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    assert client_for(dispatcher_b).get(LIST).json() == {"unread": 0, "groups": []}


def test_technicians_cannot_read_them(technician_a):
    assert client_for(technician_a).get(LIST).status_code == 403
    assert client_for(technician_a).post(LIST + "read/").status_code == 403


# ---- what the dispatcher can do with an Incomplete job ------------------------------
def test_the_dispatcher_can_return_an_incomplete_job_to_the_queue(
    org_a, me, technician_a, dispatcher_a
):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    job = job_service.incomplete_job(
        job=job,
        technician=me,
        actor=technician_a,
        reason="No part",
        follow_up_date=TOMORROW,
    )
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/unassign/", {"version": job.version}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["status"] == "unassigned"
    assert Job.objects.get(pk=job.pk).technician is None


def test_the_dispatcher_can_cancel_an_incomplete_job(
    org_a, me, technician_a, dispatcher_a
):
    job = field_job(org_a, me, dispatcher_a)
    job_service.arrive_job(job=job, technician=me, actor=technician_a)
    job = job_service.incomplete_job(
        job=job,
        technician=me,
        actor=technician_a,
        reason="No part",
        follow_up_date=TOMORROW,
    )
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/cancel/", {"reason": "Customer withdrew"}, format="json"
    )
    assert response.status_code == 200 and response.json()["status"] == "canceled"
