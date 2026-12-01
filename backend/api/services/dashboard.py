"""What the dispatcher sees first: the day at a glance (reads only, saves nothing)."""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Count, Q, Sum

from dispatch_engine.clock import Clock, SystemClock

from ..models import Job, JobPriority, JobStatus, Technician
from .jobs import local_date

WEEK_DAYS = 7
ATTENTION_LIMIT = 8
# Jobs that need a person to look at them, most pressing first.
ATTENTION_STATUSES = [JobStatus.UNASSIGNED, JobStatus.INCOMPLETE]
BUSY_STATUSES = [JobStatus.ASSIGNED, JobStatus.ONGOING, JobStatus.COMPLETED]
_PRIORITY_RANK = {JobPriority.HIGH: 0, JobPriority.NORMAL: 1, JobPriority.LOW: 2}


def _short(d: date) -> str:
    return f"{d.day} {d:%b}"


def _note(job, day: date) -> str:
    """Why this job needs a look, in a few words."""
    if job.status == JobStatus.ONGOING:
        return f"Left ongoing since {_short(job.scheduled_date)}"
    if job.status == JobStatus.INCOMPLETE:
        if job.follow_up_date is None:
            return "No follow-up day yet"
        if job.follow_up_date < day:
            return f"Follow-up day {_short(job.follow_up_date)} has passed"
        return f"Follow-up {_short(job.follow_up_date)}"
    parts = []
    if job.status == JobStatus.ASSIGNED:
        parts.append(f"Not reached on {_short(job.scheduled_date)}")
    if job.attention_reason:
        parts.append(job.attention_reason)
    if job.carried_over_count:
        times = "time" if job.carried_over_count == 1 else "times"
        parts.append(f"Carried over {job.carried_over_count} {times}")
    return " · ".join(parts)


@dataclass(frozen=True)
class DaySummary:
    day: date
    counts: dict
    total: int
    urgent_waiting: int
    technicians: list
    attention: list
    week: list


def day_summary(
    *,
    organization,
    day: date | None = None,
    week_from: date | None = None,
    clock: Clock | None = None,
):
    """`week_from` is where the 7-day strip starts (default: the day itself). The page keeps it
    still while you click through the strip, so the days do not slide under your finger."""
    now = (clock or SystemClock()).now()
    day = day or local_date(now, organization.timezone)
    jobs = Job.objects.for_organization(organization)
    on_day = jobs.filter(scheduled_date=day)

    by_status = dict(on_day.values_list("status").annotate(n=Count("id")))
    counts = {status.value: by_status.get(status.value, 0) for status in JobStatus}
    total = sum(counts.values())
    urgent_waiting = on_day.filter(
        status=JobStatus.UNASSIGNED, priority=JobPriority.HIGH
    ).count()

    load = {
        row["technician"]: row
        for row in on_day.filter(status__in=BUSY_STATUSES, technician__isnull=False)
        .values("technician")
        .annotate(
            jobs=Count("id"),
            minutes=Sum("estimated_duration_minutes"),
            done=Count("id", filter=Q(status=JobStatus.COMPLETED)),
        )
    }
    technicians = []
    for tech in (
        Technician.objects.for_organization(organization)
        .select_related("user")
        .filter(user__is_active=True)
        .order_by("user__full_name", "id")
    ):
        row = load.get(tech.pk, {})
        technicians.append(
            {
                "id": tech.pk,
                "name": tech.user.full_name,
                "jobs": row.get("jobs", 0),
                "done": row.get("done", 0),
                "minutes": row.get("minutes") or 0,
            }
        )

    today = local_date(now, organization.timezone)
    waiting = list(on_day.filter(status__in=ATTENTION_STATUSES))
    if day == today:
        # Left open from an earlier day: it blocks that technician's next job (ADR-049).
        waiting += list(jobs.filter(status=JobStatus.ONGOING, scheduled_date__lt=today))
        # Flagged by carry-over or a deactivation, and never reached by a shift that ended.
        seen = {j.pk for j in waiting}
        behind = jobs.filter(
            Q(status=JobStatus.UNASSIGNED, scheduled_date__lt=today)
            & ~Q(attention_reason="")
            | Q(status=JobStatus.ASSIGNED, scheduled_date__lt=today)
        )
        waiting += [j for j in behind if j.pk not in seen]
    waiting.sort(
        key=lambda j: (
            0
            if j.status == JobStatus.ONGOING
            else 1 + (ATTENTION_STATUSES + [JobStatus.ASSIGNED]).index(j.status),
            _PRIORITY_RANK.get(j.priority, 1),
            j.id,
        )
    )
    attention = [
        {
            "id": j.id,
            "title": j.title,
            "status": j.status,
            "priority": j.priority,
            "customer_name": j.customer_name,
            "note": _note(j, day),
        }
        for j in waiting[:ATTENTION_LIMIT]
    ]

    first = week_from or day
    last = first + timedelta(days=WEEK_DAYS - 1)
    per_day = {
        (row["scheduled_date"], row["status"]): row["n"]
        for row in jobs.filter(scheduled_date__range=(first, last))
        .values("scheduled_date", "status")
        .annotate(n=Count("id"))
    }
    week = []
    for offset in range(WEEK_DAYS):
        d = first + timedelta(days=offset)
        total_d = sum(n for (when, _), n in per_day.items() if when == d)
        week.append(
            {
                "date": d,
                "jobs": total_d,
                "unassigned": per_day.get((d, JobStatus.UNASSIGNED.value), 0),
            }
        )
    return DaySummary(day, counts, total, urgent_waiting, technicians, attention, week)
