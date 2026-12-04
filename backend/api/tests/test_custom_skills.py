"""Skills an organization adds itself, and the planner using them (ADR-035)."""

import datetime

import pytest
from django.db import IntegrityError, transaction

from api.models import Job, JobStatus, Skill
from api.services import scheduling
from dispatch_engine.clock import FixedClock

from .conftest import client_for, make_job, technician_of
from .test_jobs_api import body
from .test_technicians import patch, profile_of

URL = "/api/skills/"
UTC = datetime.UTC
NOW = datetime.datetime(2026, 11, 2, 15, 0, tzinfo=UTC)  # 9:00 in Chicago
DAY = datetime.date(2026, 11, 2)


def add(user, name):
    return client_for(user).post(URL, {"name": name}, format="json")


def listed(user):
    return client_for(user).get(URL).json()


# ---- adding -----------------------------------------------------------------
def test_a_dispatcher_adds_a_skill_of_their_own(dispatcher_a, org_a):
    response = add(dispatcher_a, "  Pool   cleaning ")
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Pool cleaning" and data["is_custom"] is True
    assert Skill.objects.get(pk=data["id"]).organization_id == org_a.pk


def test_presets_are_not_custom(dispatcher_a):
    assert {s["is_custom"] for s in listed(dispatcher_a)} == {False}


def test_a_name_that_exists_in_any_case_returns_that_skill(dispatcher_a):
    preset = Skill.objects.get(name="Plumbers")
    response = add(dispatcher_a, "plumbers")
    assert response.status_code == 200 and response.json()["id"] == preset.pk
    first = add(dispatcher_a, "Pool cleaning").json()
    again = add(dispatcher_a, "POOL CLEANING")
    assert again.status_code == 200 and again.json()["id"] == first["id"]
    assert Skill.objects.filter(name__iexact="pool cleaning").count() == 1


@pytest.mark.parametrize("name", ["", "   ", "a", "x" * 61])
def test_a_name_must_be_two_to_sixty_characters(dispatcher_a, name):
    assert add(dispatcher_a, name).status_code == 400


def test_technicians_cannot_add_skills(technician_a):
    assert add(technician_a, "Pool cleaning").status_code == 403


def test_anonymous_cannot(client):
    assert client.post(URL, {"name": "Pool cleaning"}, format="json").status_code == 401


# ---- tenant isolation -------------------------------------------------------
def test_another_organization_never_sees_or_gets_my_skill(dispatcher_a, dispatcher_b):
    mine = add(dispatcher_a, "Pool cleaning").json()
    assert mine["id"] in {s["id"] for s in listed(dispatcher_a)}
    assert mine["id"] not in {s["id"] for s in listed(dispatcher_b)}
    theirs = add(dispatcher_b, "pool cleaning")
    assert theirs.status_code == 201  # its own skill; not mine
    assert theirs.json()["id"] != mine["id"]


def test_two_organizations_may_use_the_same_custom_name(dispatcher_a, dispatcher_b):
    assert add(dispatcher_a, "Pool cleaning").status_code == 201
    assert add(dispatcher_b, "Pool cleaning").status_code == 201


def test_the_database_refuses_look_alike_names(dispatcher_a, org_a):
    Skill.objects.create(organization=org_a, name="Pool cleaning")
    with pytest.raises(IntegrityError), transaction.atomic():
        Skill.objects.create(organization=org_a, name="pool CLEANING")
    with pytest.raises(IntegrityError), transaction.atomic():
        Skill.objects.create(organization=None, name="plumbers")


def test_a_job_cannot_use_another_organizations_skill(dispatcher_a, dispatcher_b):
    theirs = add(dispatcher_b, "Pool cleaning").json()
    response = client_for(dispatcher_a).post(
        "/api/jobs/", body(skill_ids=[theirs["id"]]), format="json"
    )
    assert response.status_code == 400


def test_a_technician_cannot_get_another_organizations_skill(
    head_a, technician_a, dispatcher_b
):
    theirs = add(dispatcher_b, "Pool cleaning").json()
    response = patch(head_a, profile_of(technician_a), {"skill_ids": [theirs["id"]]})
    assert response.status_code == 400


# ---- using it ---------------------------------------------------------------
def test_a_job_can_ask_for_a_custom_skill(dispatcher_a):
    mine = add(dispatcher_a, "Pool cleaning").json()
    response = client_for(dispatcher_a).post(
        "/api/jobs/", body(skill_ids=[mine["id"]]), format="json"
    )
    assert response.status_code == 201
    assert [s["name"] for s in response.json()["acceptable_skills"]] == [
        "Pool cleaning"
    ]


def test_a_technician_can_be_given_a_custom_skill(dispatcher_a, head_a, technician_a):
    mine = add(dispatcher_a, "Pool cleaning").json()
    preset = Skill.objects.get(name="Home Cleaning")
    response = patch(
        head_a, profile_of(technician_a), {"skill_ids": [preset.pk, mine["id"]]}
    )
    assert response.status_code == 200
    assert {s["name"] for s in response.json()["skills"]} == {
        "Home Cleaning",
        "Pool cleaning",
    }


# ---- the planner ------------------------------------------------------------
@pytest.fixture
def org(org_a):
    org_a.lat, org_a.lng = 30.30, -97.70
    org_a.geocode_status = "manual"
    org_a.work_start, org_a.work_end = datetime.time(8), datetime.time(17)
    org_a.save()
    return org_a


@pytest.fixture
def pool(org):
    return Skill.objects.create(organization=org, name="Pool cleaning")


def job_needing(org, *skills):
    return make_job(
        org,
        skills=list(skills),
        scheduled_date=DAY,
        lat=30.30,
        lng=-97.70,
        slot_start=NOW + datetime.timedelta(hours=3),
        slot_end=NOW + datetime.timedelta(hours=5),
    )


def plan(org, actor):
    return scheduling.generate_schedule(
        organization=org, actor=actor, plan_date=DAY, clock=FixedClock(NOW)
    )


def test_a_custom_job_nobody_can_do_stays_in_the_queue_with_the_reason(
    org, dispatcher_a, technician_a, pool
):
    technician_of(technician_a).skills.set([Skill.objects.get(name="Plumbers")])
    job = job_needing(org, pool)
    result = plan(org, dispatcher_a)
    job.refresh_from_db()
    assert job.status == JobStatus.UNASSIGNED
    assert [u.job_id for u in result.unassigned] == [job.pk]
    assert "matching skill" in job.plan_explanation["sentence"]


def test_a_technician_with_the_custom_skill_gets_the_job(
    org, dispatcher_a, technician_a, pool
):
    expert = technician_of(technician_a)
    expert.skills.set([pool])
    job = job_needing(org, pool)
    plan(org, dispatcher_a)
    job.refresh_from_db()
    assert job.status == JobStatus.ASSIGNED and job.technician_id == expert.pk


def test_a_job_that_accepts_a_preset_or_the_custom_skill_goes_to_either(
    org, dispatcher_a, technician_a, pool
):
    cleaner = technician_of(technician_a)
    cleaner.skills.set([Skill.objects.get(name="Home Cleaning")])
    job = job_needing(org, Skill.objects.get(name="Home Cleaning"), pool)
    plan(org, dispatcher_a)
    job.refresh_from_db()
    assert job.technician_id == cleaner.pk


def test_a_custom_skill_does_not_let_a_technician_take_other_jobs(
    org, dispatcher_a, technician_a, pool
):
    technician_of(technician_a).skills.set([pool])
    plumbing = job_needing(org, Skill.objects.get(name="Plumbers"))
    plan(org, dispatcher_a)
    plumbing.refresh_from_db()
    assert plumbing.status == JobStatus.UNASSIGNED


def test_custom_and_preset_jobs_are_planned_together(
    org, dispatcher_a, technician_a, pool
):
    both = technician_of(technician_a)
    both.skills.set([pool, Skill.objects.get(name="Plumbers")])
    custom = job_needing(org, pool)
    preset = job_needing(org, Skill.objects.get(name="Plumbers"))
    plan(org, dispatcher_a)
    assert set(
        Job.objects.filter(pk__in=[custom.pk, preset.pk]).values_list(
            "technician_id", flat=True
        )
    ) == {both.pk}


# ---- creating a technician with a skill added a moment ago ------------------
def test_a_new_technician_can_be_created_with_a_custom_skill(
    head_a, dispatcher_a, org_a
):
    from api.models import Technician

    skill_id = add(dispatcher_a, "Pool cleaning").json()["id"]
    response = client_for(head_a).post(
        "/api/users/",
        {
            "email": "pool@example.com",
            "password": "Str0ng-pass-word!",
            "full_name": "Pool Tech",
            "role": "technician",
            "technician": {
                "skill_ids": [skill_id],
                "shift_start": "08:00",
                "shift_end": "17:00",
            },
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    profile = Technician.objects.get(user__email="pool@example.com")
    assert list(profile.skills.values_list("pk", flat=True)) == [skill_id]


def test_a_new_technician_cannot_be_created_with_another_organizations_skill(
    head_a, dispatcher_b
):
    foreign = add(dispatcher_b, "Solar panels").json()["id"]
    response = client_for(head_a).post(
        "/api/users/",
        {
            "email": "x@example.com",
            "password": "Str0ng-pass-word!",
            "full_name": "X",
            "role": "technician",
            "technician": {
                "skill_ids": [foreign],
                "shift_start": "08:00",
                "shift_end": "17:00",
            },
        },
        format="json",
    )
    assert response.status_code == 400


# ---- a kind of work the organization added (ADR-037) -------------------------
def other_body(skill_id, **extra):
    return body(category="other", skill_ids=[skill_id], **extra)


def test_a_job_of_a_new_kind_of_work_needs_its_skill(dispatcher_a):
    response = client_for(dispatcher_a).post(
        "/api/jobs/", body(category="other"), format="json"
    )
    assert response.status_code == 400
    assert "skill" in str(response.json()).lower()


def test_a_new_kind_of_work_is_a_skill_technicians_can_be_given(dispatcher_a, head_a):
    skill_id = add(dispatcher_a, "Solar panel install").json()["id"]
    created = client_for(dispatcher_a).post(
        "/api/jobs/", other_body(skill_id), format="json"
    )
    assert created.status_code == 201, created.content
    assert created.json()["category"] == "other"
    assert [s["name"] for s in created.json()["acceptable_skills"]] == [
        "Solar panel install"
    ]
    # the same skill is in the list the technician form offers
    assert "Solar panel install" in [s["name"] for s in listed(dispatcher_a)]


def test_the_planner_places_a_new_kind_of_work_with_a_technician_who_has_the_skill(
    org, dispatcher_a, technician_a
):
    skill_id = add(dispatcher_a, "Solar panel install").json()["id"]
    created = client_for(dispatcher_a).post(
        "/api/jobs/", other_body(skill_id), format="json"
    )
    assert created.status_code == 201, created.content
    Job.objects.filter(pk=created.json()["id"]).update(
        lat=30.30,
        lng=-97.70,
        scheduled_date=DAY,
        slot_start=NOW + datetime.timedelta(hours=3),
        slot_end=NOW + datetime.timedelta(hours=5),
    )
    expert = technician_of(technician_a)
    expert.skills.set([Skill.objects.get(name="Plumbers")])
    plan(org, dispatcher_a)
    assert Job.objects.get(pk=created.json()["id"]).technician_id is None
    expert.skills.add(skill_id)  # the same skill, now on the technician form's list
    plan(org, dispatcher_a)
    assert Job.objects.get(pk=created.json()["id"]).technician_id == expert.pk


def test_editing_a_job_keeps_and_accepts_the_organizations_own_skill(
    dispatcher_a, org_a
):
    """Production bug: the edit form sent the job's own custom skill back and was told the
    skill 'does not exist', because the update serializer had no request to find the
    organization from."""
    from api.tests.conftest import make_job

    pool = Skill.objects.create(organization=org_a, name="Pool care")
    job = make_job(org_a, description="Old")
    job.acceptable_skills.set([pool])
    response = client_for(dispatcher_a).patch(
        f"/api/jobs/{job.pk}/",
        {"version": job.version, "skill_ids": [pool.pk], "description": "New"},
        format="json",
    )
    assert response.status_code == 200, response.content
    job.refresh_from_db()
    assert list(job.acceptable_skills.all()) == [pool]
    assert job.description == "New"


def test_editing_a_job_still_refuses_another_organizations_skill(
    dispatcher_a, dispatcher_b, org_a
):
    from api.tests.conftest import make_job

    theirs = Skill.objects.create(
        organization=dispatcher_b.organization, name="Theirs only"
    )
    job = make_job(org_a)
    response = client_for(dispatcher_a).patch(
        f"/api/jobs/{job.pk}/",
        {"version": job.version, "skill_ids": [theirs.pk]},
        format="json",
    )
    assert response.status_code == 400
