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
ATTENTION_STATUSES = [JobStatus.UNASSIGNED, JobStatus.INCOMPLETE, JobStatus.FAILED]
BUSY_STATUSES = [JobStatus.ASSIGNED, JobStatus.ONGOING, JobStatus.COMPLETED]
_PRIORITY_RANK = {JobPriority.HIGH: 0, JobPriority.NORMAL: 1, JobPriority.LOW: 2}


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

    waiting = list(on_day.filter(status__in=ATTENTION_STATUSES))
    waiting.sort(
        key=lambda j: (
            ATTENTION_STATUSES.index(j.status),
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
