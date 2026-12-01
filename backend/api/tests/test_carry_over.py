"""ADR-050: unfinished jobs move to the next day by themselves, and the cases a person
must decide are flagged instead."""

import datetime
import io

import pytest
from django.core.management import call_command

from api.models import Job, JobStatusHistory
from api.services import dashboard
from api.services import jobs as job_service
from api.services.carry_over import carry_over_organization

from .conftest import TOMORROW, client_for, make_job, technician_of

UTC = datetime.UTC


def at(day, hour=12):
    return datetime.datetime.combine(day, datetime.time(hour), tzinfo=UTC)


D1 = datetime.date(2026, 11, 2)
D2 = datetime.date(2026, 11, 3)
D3 = datetime.date(2026, 11, 4)


@pytest.fixture
def org(org_a):
    org_a.timezone = "UTC"
    org_a.work_start = datetime.time(8)
    org_a.work_end = datetime.time(17)
    org_a.save()
    return org_a


def flexible(org, day=D1, **fields):
    start = datetime.datetime.combine(day, org.work_start, tzinfo=UTC)
    end = datetime.datetime.combine(day, org.work_end, tzinfo=UTC)
    return make_job(
        org,
        scheduled_date=day,
        slot_start=start,
        slot_end=end,
        slot_is_fixed=False,
        **fields,
    )


def reload(job):
    return Job.objects.get(pk=job.pk)


def test_an_unassigned_job_from_yesterday_moves_to_today_with_todays_hours(org):
    job = flexible(org)
    result = carry_over_organization(org, now=at(D2))
    job = reload(job)
    assert result == {"moved": 1, "flagged": 0}
    assert job.scheduled_date == D2
    assert job.slot_start == datetime.datetime.combine(D2, org.work_start, tzinfo=UTC)
    assert job.slot_end == datetime.datetime.combine(D2, org.work_end, tzinfo=UTC)
    assert job.carried_over_count == 1 and job.attention_reason == ""
    row = JobStatusHistory.objects.filter(job=job, kind="edit").latest("id")
    assert row.changed_by is None
    assert row.changes["scheduled_date"] == [D1.isoformat(), D2.isoformat()]


def test_running_it_again_changes_nothing(org):
    job = flexible(org)
    carry_over_organization(org, now=at(D2))
    version = reload(job).version
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 0}
    assert reload(job).version == version
    assert reload(job).carried_over_count == 1


def test_a_job_for_today_or_later_stays(org):
    today, later = flexible(org, D2), flexible(org, D3)
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 0}
    assert reload(today).scheduled_date == D2 and reload(later).scheduled_date == D3


def test_an_urgent_job_just_changes_day(org):
    job = make_job(
        org, is_urgent=True, slot_start=None, slot_end=None, scheduled_date=D1
    )
    carry_over_organization(org, now=at(D2))
    job = reload(job)
    assert job.scheduled_date == D2 and job.slot_start is None


def test_the_organizations_clock_decides_what_today_is(org):
    org.timezone = "Pacific/Auckland"  # already Nov 3 there while it is Nov 2 in UTC
    org.save()
    job = flexible(org)
    carry_over_organization(org, now=datetime.datetime(2026, 11, 2, 12, tzinfo=UTC))
    assert reload(job).scheduled_date == D2
    org.timezone = "Pacific/Honolulu"  # still Nov 2 there at 06:00 UTC on Nov 3
    org.save()
    other = flexible(org, D2)
    carry_over_organization(org, now=datetime.datetime(2026, 11, 3, 6, tzinfo=UTC))
    assert reload(other).scheduled_date == D2


def test_a_job_that_was_never_started_comes_back_from_the_technician(
    org, dispatcher_a, technician_a
):
    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org), "assigned", dispatcher_a, technician=tech
    )
    result = carry_over_organization(org, now=at(D2))
    job = reload(job)
    assert result["moved"] == 1
    assert job.status == "unassigned" and job.technician is None
    assert job.sequence_position is None and job.scheduled_date == D2
    reasons = list(job.history.filter(kind="status").values_list("reason", flat=True))
    assert "Not reached on 2 Nov" in reasons


def test_an_ongoing_or_completed_job_is_left_alone(org, dispatcher_a, technician_a):
    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org), "assigned", dispatcher_a, technician=tech
    )
    job = job_service.arrive_job(job=job, technician=tech, actor=technician_a)
    assert carry_over_organization(org, now=at(D3)) == {"moved": 0, "flagged": 0}
    assert reload(job).status == "ongoing" and reload(job).scheduled_date == D1


def incomplete(org, dispatcher_a, technician_a, follow_up, **fields):
    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org, **fields), "assigned", dispatcher_a, technician=tech
    )
    job = job_service.arrive_job(job=job, technician=tech, actor=technician_a)
    job = job_service.incomplete_job(
        job=job,
        technician=tech,
        actor=technician_a,
        reason="No part",
        follow_up_date=TOMORROW,
    )
    # The day is checked against the real clock when it is set; these tests live in 2026.
    Job.objects.filter(pk=job.pk).update(follow_up_date=follow_up)
    return reload(job)


def test_an_incomplete_job_returns_on_its_follow_up_day_not_before(
    org, dispatcher_a, technician_a
):
    job = incomplete(org, dispatcher_a, technician_a, D3)
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 0}
    assert reload(job).status == "incomplete"
    assert carry_over_organization(org, now=at(D3)) == {"moved": 1, "flagged": 0}
    job = reload(job)
    assert job.status == "unassigned" and job.scheduled_date == D3
    assert job.follow_up_date is None and job.technician is None
    assert job.carried_over_count == 1


def test_a_cannot_be_done_job_waits_for_a_person(org, dispatcher_a, technician_a):
    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org), "assigned", dispatcher_a, technician=tech
    )
    job = job_service.arrive_job(job=job, technician=tech, actor=technician_a)
    job_service.incomplete_job(
        job=job,
        technician=tech,
        actor=technician_a,
        reason="Wrong address",
        not_viable=True,
    )
    assert carry_over_organization(org, now=at(D3)) == {"moved": 0, "flagged": 0}
    assert reload(job).status == "incomplete"


def test_a_job_with_an_agreed_time_is_flagged_not_moved(org):
    job = make_job(org, slot_start=at(D1, 10), slot_end=at(D1, 12), scheduled_date=D1)
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 1}
    job = reload(job)
    assert job.scheduled_date == D1
    assert job.attention_reason == "Missed its appointment"
    assert carry_over_organization(org, now=at(D3)) == {"moved": 0, "flagged": 0}


def test_an_assigned_job_with_an_agreed_time_is_released_and_flagged(
    org, dispatcher_a, technician_a
):
    tech = technician_of(technician_a)
    job = make_job(org, slot_start=at(D1, 10), slot_end=at(D1, 12), scheduled_date=D1)
    job = job_service.transition(job, "assigned", dispatcher_a, technician=tech)
    carry_over_organization(org, now=at(D2))
    job = reload(job)
    assert job.status == "unassigned" and job.technician is None
    assert job.attention_reason == "Missed its appointment"


def test_the_fourth_move_is_refused_and_the_job_is_flagged(org):
    job = flexible(org)
    for n, day in enumerate((D2, D3, datetime.date(2026, 11, 5)), start=1):
        carry_over_organization(org, now=at(day))
        assert reload(job).carried_over_count == n
    result = carry_over_organization(org, now=at(datetime.date(2026, 11, 6)))
    job = reload(job)
    assert result == {"moved": 0, "flagged": 1}
    assert job.attention_reason == "Carried over 3 times"
    assert job.scheduled_date == datetime.date(2026, 11, 5)


def test_a_job_whose_address_was_edited_is_flagged(org, dispatcher_a):
    job = flexible(org)
    JobStatusHistory.objects.create(
        organization=org, job=job, from_status="unassigned", to_status="unassigned",
        changed_by=dispatcher_a, kind="edit", changes={"address": ["a", "b"]},
    )  # fmt: skip
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 1}
    assert reload(job).attention_reason == "Address changed, check before planning"


def test_an_address_edit_before_the_last_assignment_does_not_count(
    org, dispatcher_a, technician_a
):
    tech = technician_of(technician_a)
    job = flexible(org)
    JobStatusHistory.objects.create(
        organization=org, job=job, from_status="unassigned", to_status="unassigned",
        kind="edit", changes={"address": ["a", "b"]},
    )  # fmt: skip
    job = job_service.transition(reload(job), "assigned", dispatcher_a, technician=tech)
    assert carry_over_organization(org, now=at(D2)) == {"moved": 1, "flagged": 0}


def test_a_person_giving_a_new_day_resets_the_count_and_the_flag(org, dispatcher_a):
    job = flexible(org)
    for day in (D2, D3, datetime.date(2026, 11, 5)):
        carry_over_organization(org, now=at(day))
    carry_over_organization(org, now=at(datetime.date(2026, 11, 6)))
    job = reload(job)
    assert job.attention_reason
    new_start = at(datetime.date(2026, 11, 7), 9)
    job = job_service.update_job(
        job=job,
        client_version=job.version,
        actor=dispatcher_a,
        slot_start=new_start,
        slot_end=new_start + datetime.timedelta(hours=2),
        scheduled_date=new_start.date(),
    )
    assert job.carried_over_count == 0 and job.attention_reason == ""


def test_without_opening_hours_a_flexible_job_is_flagged(org):
    job = flexible(org)
    org.work_start = org.work_end = None
    org.save()
    job = reload(job)
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 1}
    assert reload(job).attention_reason == "Set the opening hours first"


def test_another_organization_is_not_touched(org, org_b):
    mine, theirs = flexible(org), make_job(org_b, scheduled_date=D1)
    carry_over_organization(org, now=at(D2))
    assert (
        reload(theirs).scheduled_date == D1 and reload(theirs).carried_over_count == 0
    )
    assert reload(mine).scheduled_date == D2


def test_the_command_runs_for_every_organization(org, org_b):
    flexible(org)
    out = io.StringIO()
    call_command("carry_over_jobs", stdout=out)
    assert "Org A:" in out.getvalue() and "Org B:" in out.getvalue()


def test_releasing_a_deactivated_technicians_jobs_keeps_the_day_and_flags_them(
    org, dispatcher_a, technician_a
):
    from api.services.jobs import release_assigned_jobs

    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org, D3), "assigned", dispatcher_a, technician=tech
    )
    release_assigned_jobs(tech, dispatcher_a)
    job = reload(job)
    assert job.status == "unassigned" and job.scheduled_date == D3
    assert job.attention_reason == "Technician deactivated"
    job_service.transition(job, "assigned", dispatcher_a, technician=tech)
    assert reload(job).attention_reason == ""


def test_requeuing_an_incomplete_job_by_hand_puts_it_on_a_day_that_has_not_passed(
    org, dispatcher_a, technician_a
):
    job = incomplete(org, dispatcher_a, technician_a, datetime.date(2099, 1, 1))
    job = job_service.transition(reload(job), "unassigned", dispatcher_a)
    assert job.scheduled_date == datetime.date(2099, 1, 1)


def test_the_dashboard_lists_flagged_and_not_reached_jobs_with_a_note(
    org, dispatcher_a, technician_a
):
    from api.services.dashboard import day_summary

    class Clock:
        def now(self):
            return at(D3)

    flagged = make_job(
        org, slot_start=at(D1, 10), slot_end=at(D1, 12), scheduled_date=D1
    )
    Job.objects.filter(pk=flagged.pk).update(attention_reason="Missed its appointment")
    tech = technician_of(technician_a)
    stale = job_service.transition(
        flexible(org), "assigned", dispatcher_a, technician=tech
    )
    summary = day_summary(organization=org, day=D3, clock=Clock())
    notes = {item["id"]: item["note"] for item in summary.attention}
    assert notes[flagged.pk] == "Missed its appointment"
    assert notes[stale.pk] == "Not reached on 2 Nov"
    earlier = day_summary(organization=org, day=D2, clock=Clock())
    assert earlier.attention == []
    assert dashboard  # imported for the module under test
    assert client_for(dispatcher_a)


def test_an_address_edit_after_the_last_assignment_does_count(
    org, dispatcher_a, technician_a
):
    tech = technician_of(technician_a)
    job = job_service.transition(
        flexible(org), "assigned", dispatcher_a, technician=tech
    )
    job = job_service.transition(job, "unassigned", dispatcher_a)
    JobStatusHistory.objects.create(
        organization=org,
        job=job,
        from_status="unassigned",
        to_status="unassigned",
        kind="edit",
        changes={"address": ["a", "b"]},
    )
    assert carry_over_organization(org, now=at(D2)) == {"moved": 0, "flagged": 1}
