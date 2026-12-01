"""ADR-049: an Incomplete job says when it will be done, and a dispatcher can close an
Ongoing job the technician left open. A technician still sees the job they left open."""

import datetime

import pytest
from django.utils import timezone

from api.models import Job, JobStatusHistory
from api.services import dashboard
from api.services import jobs as job_service

from .conftest import TOMORROW, Role, client_for, make_job, make_user, technician_of

YESTERDAY = (timezone.now() - datetime.timedelta(days=3)).date()


@pytest.fixture
def me(org_a, technician_a):
    return technician_of(technician_a)


def ongoing(org, technician, dispatcher, actor, **fields):
    job = make_job(org, **fields)
    job = job_service.transition(job, "assigned", dispatcher, technician=technician)
    return job_service.arrive_job(job=job, technician=technician, actor=actor)


def code(response):
    return response.data["detail"].code


def tech_post(user, job, action, body):
    return client_for(user).post(
        f"/api/technician/me/jobs/{job.pk}/{action}/", body, format="json"
    )


# ---- the technician's incomplete needs a day ------------------------------------------
def test_incomplete_needs_a_follow_up_day(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    missing = tech_post(technician_a, job, "incomplete", {"reason": "No part"})
    assert missing.status_code == 400 and "follow_up_date" in missing.json()
    assert Job.objects.get(pk=job.pk).status == "ongoing"


def test_a_day_in_the_past_is_refused_with_a_message(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    body = {"reason": "No part", "follow_up_date": YESTERDAY.isoformat()}
    response = tech_post(technician_a, job, "incomplete", body)
    assert response.status_code == 400
    assert "past" in response.json()["follow_up_date"][0]
    assert Job.objects.get(pk=job.pk).status == "ongoing"


def test_incomplete_keeps_the_day_and_the_history_shows_the_reason(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    body = {"reason": "No part", "follow_up_date": TOMORROW.isoformat()}
    response = tech_post(technician_a, job, "incomplete", body)
    assert response.status_code == 200
    assert response.json()["follow_up_date"] == TOMORROW.isoformat()
    saved = Job.objects.get(pk=job.pk)
    assert saved.status == "incomplete" and saved.follow_up_date == TOMORROW


def test_cannot_be_done_has_no_day_and_wipes_nothing_else(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    response = tech_post(technician_a, job, "not-viable", {"reason": "Wrong address"})
    assert response.status_code == 200
    saved = Job.objects.get(pk=job.pk)
    assert saved.status == "incomplete" and saved.follow_up_date is None


def test_leaving_incomplete_clears_the_day(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    tech_post(
        technician_a, job, "incomplete",
        {"reason": "No part", "follow_up_date": TOMORROW.isoformat()},
    )  # fmt: skip
    job = Job.objects.get(pk=job.pk)
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/unassign/", {"version": job.version}, format="json"
    )
    assert response.status_code == 200
    assert Job.objects.get(pk=job.pk).follow_up_date is None


def test_canceling_an_incomplete_job_clears_the_day(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    tech_post(
        technician_a, job, "incomplete",
        {"reason": "No part", "follow_up_date": TOMORROW.isoformat()},
    )  # fmt: skip
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/cancel/", {"reason": "Customer left"}, format="json"
    )
    assert response.status_code == 200
    assert Job.objects.get(pk=job.pk).follow_up_date is None


# ---- a dispatcher changes the day ----------------------------------------------------
def incomplete(org, me, technician_a, dispatcher_a, day=TOMORROW):
    job = ongoing(org, me, dispatcher_a, technician_a)
    return job_service.incomplete_job(
        job=job, technician=me, actor=technician_a, reason="No part", follow_up_date=day
    )


def test_the_dispatcher_can_move_the_day_and_one_edit_row_records_it(
    org_a, me, technician_a, dispatcher_a
):
    job = incomplete(org_a, me, technician_a, dispatcher_a)
    later = TOMORROW + datetime.timedelta(days=2)
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/",
        {"version": job.version, "follow_up_date": later.isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["follow_up_date"] == later.isoformat()
    row = JobStatusHistory.objects.filter(job=job, kind="edit").get()
    assert row.changes == {"follow_up_date": [TOMORROW.isoformat(), later.isoformat()]}
    assert row.changed_by == dispatcher_a


def test_giving_the_same_day_changes_nothing(org_a, me, technician_a, dispatcher_a):
    job = incomplete(org_a, me, technician_a, dispatcher_a)
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/",
        {"version": job.version, "follow_up_date": TOMORROW.isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert not JobStatusHistory.objects.filter(job=job, kind="edit").exists()
    assert Job.objects.get(pk=job.pk).version == job.version


def test_a_cannot_be_done_job_can_be_given_a_day(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    job = job_service.incomplete_job(
        job=job,
        technician=me,
        actor=technician_a,
        reason="Wrong address",
        not_viable=True,
    )
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/",
        {"version": job.version, "follow_up_date": TOMORROW.isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert Job.objects.get(pk=job.pk).follow_up_date == TOMORROW


@pytest.mark.parametrize(
    ("day", "code"),
    [(YESTERDAY, 400), (None, 400)],
)
def test_follow_up_refuses_a_past_or_missing_day(
    org_a, me, technician_a, dispatcher_a, day, code
):
    job = incomplete(org_a, me, technician_a, dispatcher_a)
    body = {"version": job.version}
    if day:
        body["follow_up_date"] = day.isoformat()
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/", body, format="json"
    )
    assert response.status_code == code


def test_follow_up_only_for_an_incomplete_job(org_a, dispatcher_a):
    job = make_job(org_a)
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/",
        {"version": job.version, "follow_up_date": TOMORROW.isoformat()},
        format="json",
    )
    assert response.status_code == 409


def test_follow_up_with_a_stale_version_is_409(org_a, me, technician_a, dispatcher_a):
    job = incomplete(org_a, me, technician_a, dispatcher_a)
    response = client_for(dispatcher_a).post(
        f"/api/jobs/{job.pk}/follow-up/",
        {"version": job.version - 1, "follow_up_date": TOMORROW.isoformat()},
        format="json",
    )
    assert response.status_code == 409 and code(response) == "stale_version"


def test_a_technician_cannot_use_the_dispatchers_endpoints(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    client = client_for(technician_a)
    body = {"version": job.version, "outcome": "completed"}
    assert (
        client.post(f"/api/jobs/{job.pk}/close/", body, format="json").status_code
        == 403
    )
    assert (
        client.post(
            f"/api/jobs/{job.pk}/follow-up/",
            {"version": 1, "follow_up_date": TOMORROW.isoformat()},
            format="json",
        ).status_code
        == 403
    )


# ---- a dispatcher closes a job the technician left open --------------------------------
def close(user, job, **body):
    body.setdefault("version", job.version)
    return client_for(user).post(f"/api/jobs/{job.pk}/close/", body, format="json")


def test_closing_as_completed_says_who_did_it(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    response = close(
        dispatcher_a, job, outcome="completed", reason="Customer confirmed"
    )
    assert response.status_code == 200 and response.json()["status"] == "completed"
    row = JobStatusHistory.objects.filter(job=job, to_status="completed").get()
    assert row.reason == "Closed by dispatcher: Customer confirmed"
    assert row.changed_by == dispatcher_a
    assert Job.objects.get(pk=job.pk).completed_at is not None


def test_closing_as_completed_needs_no_reason(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    assert close(dispatcher_a, job, outcome="completed").status_code == 200
    row = JobStatusHistory.objects.filter(job=job, to_status="completed").get()
    assert row.reason == "Closed by dispatcher"


def test_closing_as_incomplete_needs_a_reason_and_a_day(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    no_reason = close(
        dispatcher_a, job, outcome="incomplete", follow_up_date=TOMORROW.isoformat()
    )
    assert no_reason.status_code == 400 and "reason" in no_reason.json()
    no_day = close(dispatcher_a, job, outcome="incomplete", reason="Left open")
    assert no_day.status_code == 400 and "follow_up_date" in no_day.json()
    past = close(
        dispatcher_a, job, outcome="incomplete", reason="Left open",
        follow_up_date=YESTERDAY.isoformat(),
    )  # fmt: skip
    assert past.status_code == 400 and "follow_up_date" in past.json()
    assert Job.objects.get(pk=job.pk).status == "ongoing"


def test_closing_as_incomplete_rests_it_with_the_day_and_counts_the_attempt(
    org_a, me, technician_a, dispatcher_a
):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    response = close(
        dispatcher_a, job, outcome="incomplete", reason="Technician unreachable",
        follow_up_date=TOMORROW.isoformat(),
    )  # fmt: skip
    assert response.status_code == 200
    saved = Job.objects.get(pk=job.pk)
    assert saved.status == "incomplete" and saved.follow_up_date == TOMORROW
    assert saved.attempt_count == 1


def test_the_technician_can_start_the_next_job_once_it_is_closed(
    org_a, me, technician_a, dispatcher_a
):
    stuck = ongoing(org_a, me, dispatcher_a, technician_a)
    nxt = make_job(org_a, title="Next")
    nxt = job_service.transition(nxt, "assigned", dispatcher_a, technician=me)
    blocked = tech_post(technician_a, nxt, "arrive", None)
    assert blocked.status_code == 409 and code(blocked) == "another_job_ongoing"
    close(dispatcher_a, stuck, outcome="completed")
    assert tech_post(technician_a, nxt, "arrive", None).status_code == 200


@pytest.mark.parametrize("status", ["unassigned", "assigned", "completed"])
def test_only_an_ongoing_job_can_be_closed(
    org_a, me, technician_a, dispatcher_a, status
):
    job = make_job(org_a)
    if status != "unassigned":
        job = job_service.transition(job, "assigned", dispatcher_a, technician=me)
    if status == "completed":
        job = job_service.arrive_job(job=job, technician=me, actor=technician_a)
        job = job_service.complete_job(job=job, technician=me, actor=technician_a)
    response = close(dispatcher_a, job, outcome="completed")
    assert response.status_code == 409 and code(response) == "illegal_transition"


def test_closing_with_a_stale_version_is_409(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    response = close(dispatcher_a, job, outcome="completed", version=job.version - 1)
    assert response.status_code == 409 and code(response) == "stale_version"
    assert Job.objects.get(pk=job.pk).status == "ongoing"


def test_an_unknown_outcome_is_400(org_a, me, technician_a, dispatcher_a):
    job = ongoing(org_a, me, dispatcher_a, technician_a)
    assert close(dispatcher_a, job, outcome="failed").status_code == 400


# ---- the technician still sees a job left open from an earlier day ----------------------
def test_a_job_left_ongoing_from_an_earlier_day_is_still_on_the_technicians_list(
    org_a, me, technician_a, dispatcher_a
):
    old = ongoing(org_a, me, dispatcher_a, technician_a, scheduled_date=YESTERDAY)
    other_day = make_job(org_a, title="Another day", scheduled_date=YESTERDAY)
    job_service.transition(other_day, "assigned", dispatcher_a, technician=me)
    today = timezone.now().date().isoformat()
    ids = [
        r["id"]
        for r in client_for(technician_a)
        .get(f"/api/technician/me/jobs/?date={today}")
        .json()
    ]
    assert ids == [old.pk]  # the open one yes; an Assigned one from that day no


def test_someone_elses_ongoing_job_is_not_on_my_list(
    org_a, me, technician_a, dispatcher_a
):
    other = make_user(org_a, Role.TECHNICIAN, "tech-2@example.com")
    theirs = ongoing(
        org_a, technician_of(other), dispatcher_a, other, scheduled_date=YESTERDAY
    )
    today = timezone.now().date().isoformat()
    rows = client_for(technician_a).get(f"/api/technician/me/jobs/?date={today}").json()
    assert theirs.pk not in [r["id"] for r in rows]


# ---- Needs a look ----------------------------------------------------------------------
def attention_for(org, day):
    return {
        a["id"]: a for a in dashboard.day_summary(organization=org, day=day).attention
    }


def test_needs_a_look_shows_an_old_ongoing_job_only_on_today(
    org_a, me, technician_a, dispatcher_a
):
    old = ongoing(org_a, me, dispatcher_a, technician_a, scheduled_date=YESTERDAY)
    today = job_service.local_date(None, org_a.timezone)
    note = attention_for(org_a, today)[old.pk]["note"]
    assert note == f"Left ongoing since {YESTERDAY.day} {YESTERDAY:%b}"
    assert old.pk not in attention_for(org_a, today + datetime.timedelta(days=1))
    assert old.pk not in attention_for(
        org_a, YESTERDAY
    )  # that day's own list is unchanged


def test_needs_a_look_tells_the_incomplete_days(org_a, me, technician_a, dispatcher_a):
    today = job_service.local_date(None, org_a.timezone)
    with_day = incomplete(org_a, me, technician_a, dispatcher_a, day=TOMORROW)
    no_day = ongoing(org_a, me, dispatcher_a, technician_a)
    no_day = job_service.incomplete_job(
        job=no_day, technician=me, actor=technician_a, reason="x", not_viable=True
    )
    for job in (with_day, no_day):
        Job.objects.filter(pk=job.pk).update(scheduled_date=today)
    notes = {k: v["note"] for k, v in attention_for(org_a, today).items()}
    assert notes[with_day.pk] == f"Follow-up {TOMORROW.day} {TOMORROW:%b}"
    assert notes[no_day.pk] == "No follow-up day yet"
    passed = Job.objects.get(pk=with_day.pk)
    Job.objects.filter(pk=passed.pk).update(follow_up_date=YESTERDAY)
    assert attention_for(org_a, today)[passed.pk]["note"].endswith("has passed")


def test_the_oldest_stuck_ongoing_job_is_listed_first(
    org_a, me, technician_a, dispatcher_a
):
    today = job_service.local_date(None, org_a.timezone)
    waiting = make_job(org_a, title="Waiting", scheduled_date=today)
    old = ongoing(org_a, me, dispatcher_a, technician_a, scheduled_date=YESTERDAY)
    ids = [
        a["id"] for a in dashboard.day_summary(organization=org_a, day=today).attention
    ]
    assert ids.index(old.pk) < ids.index(waiting.pk)


def test_another_organizations_open_job_is_not_shown(org_a, org_b):
    other = make_user(org_b, Role.TECHNICIAN, "b-tech@example.com")
    boss = make_user(org_b, Role.DISPATCHER, "b-disp@example.com")
    theirs = ongoing(org_b, technician_of(other), boss, other, scheduled_date=YESTERDAY)
    today = job_service.local_date(None, org_a.timezone)
    assert theirs.pk not in attention_for(org_a, today)
