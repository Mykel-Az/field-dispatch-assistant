"""Carry-over (ADR-050): unfinished work moves to the next day by itself.

Run once a night per organization (`manage.py carry_over_jobs`); safe to run any number
of times, because a job moved to today is no longer behind. "Today" is the organization's
own calendar day, never the server's.

What it moves, onto today:
- an Unassigned job whose day has passed;
- an Assigned job whose day has passed and that was never started (the shift ended:
  "Not reached"), which also goes back to Unassigned;
- an Incomplete job whose follow-up day has come, back to Unassigned.

What it will not move, so a person decides (the job is flagged and listed under
"Needs a look", with the reason): a job with an agreed time ("Missed its appointment"),
a job whose address was edited since it was last planned, a job already moved three
times, and one whose organization has no opening hours to give it a window.
"""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from dispatch_engine import lifecycle as lc

from ..models import Job, JobStatus, JobStatusHistory
from . import jobs as job_service

MAX_CARRY_OVERS = 3
MISSED = "Missed its appointment"
ADDRESS_CHANGED = "Address changed, check before planning"
TOO_OFTEN = f"Carried over {MAX_CARRY_OVERS} times"
NO_HOURS = "Set the opening hours first"


def _short(d):
    return f"{d.day} {d:%b}"


def _address_changed_since_planned(job):
    """An address edit newer than the last time the job was planned or given a day.

    A planned job's address is locked, so an edit made before its last assignment was
    already used by that plan. A day set by a person or by an earlier carry-over also
    counts as having looked at the address."""
    history = JobStatusHistory.objects.filter(job=job)
    address = (
        history.filter(kind="edit", changes__has_key="address")
        .order_by("-created_at")
        .first()
    )
    if address is None:
        return False
    marks = [
        row.created_at
        for row in (
            history.filter(kind="status", to_status=JobStatus.ASSIGNED)
            .order_by("-created_at")
            .first(),
            history.filter(
                Q(changes__has_key="scheduled_date") | Q(changes__has_key="slot_start"),
                kind="edit",
            )
            .order_by("-created_at")
            .first(),
        )
        if row is not None
    ]
    return not marks or address.created_at > max(marks)


def _verdict(job, today, organization):
    """None to move it on, or why a person must look at it."""
    if job.slot_is_fixed and job.slot_start is not None:
        return MISSED
    if _address_changed_since_planned(job):
        return ADDRESS_CHANGED
    if job.carried_over_count >= MAX_CARRY_OVERS:
        return TOO_OFTEN
    if job.slot_start is not None and (
        organization.work_start is None or organization.work_end is None
    ):
        return NO_HOURS
    return None


def _carry(pk, today):
    """One job, under its row lock. Returns "moved", "flagged" or None (nothing to do)."""
    with transaction.atomic():
        job = Job.objects.select_for_update().select_related("organization").get(pk=pk)
        origin = job.scheduled_date
        status = job.status
        due = (
            (
                status == JobStatus.UNASSIGNED
                and origin is not None
                and origin < today
                and not job.attention_reason
            )
            or (status == JobStatus.ASSIGNED and origin is not None and origin < today)
            or (
                status == JobStatus.INCOMPLETE
                and job.follow_up_date is not None
                and job.follow_up_date <= today
            )
        )
        if not due:
            return None
        why = _verdict(job, today, job.organization)
        if status == JobStatus.ASSIGNED:
            reason = f"Not reached on {_short(origin)}"
        elif status == JobStatus.INCOMPLETE:
            reason = f"Follow-up day {_short(job.follow_up_date)} reached"
        else:
            reason = ""
        if status != JobStatus.UNASSIGNED:
            job = job_service.transition(
                job, lc.UNASSIGNED, None, reason, attention=why or "", today=today
            )
            job.refresh_from_db()
        if why:
            if status == JobStatus.UNASSIGNED:
                job.attention_reason = why
                job.version += 1
                job.save(update_fields=["attention_reason", "version", "updated_at"])
                job_service._record_edit(
                    job, actor=None, changes={"needs_a_look": ["", why]}
                )
            return "flagged"
        job_service.move_to_day(job, today)
        job.carried_over_count += 1
        job.version += 1
        job.save()
        job_service._record_edit(
            job,
            actor=None,
            changes={
                "scheduled_date": [origin.isoformat(), job.scheduled_date.isoformat()],
                "carried_over_count": [
                    job.carried_over_count - 1,
                    job.carried_over_count,
                ],
            },
        )
        return "moved"


def carry_over_organization(organization, now=None):
    """Move what is behind on `organization`'s calendar. Returns {"moved": n, "flagged": n}."""
    today = job_service.local_date(now or timezone.now(), organization.timezone)
    pks = list(
        Job.objects.filter(organization=organization)
        .filter(
            Q(
                status=JobStatus.UNASSIGNED,
                scheduled_date__lt=today,
                attention_reason="",
            )
            | Q(status=JobStatus.ASSIGNED, scheduled_date__lt=today)
            | Q(status=JobStatus.INCOMPLETE, follow_up_date__lte=today)
        )
        .order_by("id")
        .values_list("pk", flat=True)
    )
    result = {"moved": 0, "flagged": 0}
    for pk in pks:
        outcome = _carry(pk, today)
        if outcome:
            result[outcome] += 1
    return result


__all__ = ["MAX_CARRY_OVERS", "carry_over_organization"]
