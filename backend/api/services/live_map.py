"""The live map (ADR-051): where each technician's day stands, from what they logged.

Not GPS. A technician's position is the place of the last thing they did in the app
(arrived at a job, finished or reported one), or the office at the start of the day.
Reads only; saves nothing.
"""

from datetime import date

from django.utils import timezone

from ..models import Job, JobStatus
from .jobs import local_date

# What the day's route is made of. Canceled and Unassigned jobs are not on a route.
ON_ROUTE = [
    JobStatus.ASSIGNED,
    JobStatus.ONGOING,
    JobStatus.COMPLETED,
    JobStatus.INCOMPLETE,
]
# Stop states, in words the map's legend uses.
DONE, TRIED, ONGOING, NEXT, TODO = "done", "tried", "ongoing", "next", "todo"


def _when(job):
    return job.completed_at or job.arrived_at


def _stop(job, state):
    return {
        "job_id": job.pk,
        "title": job.title,
        "status": job.status,
        "state": state,
        "lat": job.lat,
        "lng": job.lng,
        "arrived_at": job.arrived_at,
        "completed_at": job.completed_at,
        "estimated_arrival": job.estimated_arrival,
    }


def _technician_day(technician, jobs, office):
    visited = sorted(
        (j for j in jobs if j.arrived_at is not None),
        key=lambda j: (j.arrived_at, j.pk),
    )
    ahead = sorted(
        (j for j in jobs if j.arrived_at is None and j.status == JobStatus.ASSIGNED),
        key=lambda j: (
            j.sequence_position is None,
            j.sequence_position or 0,
            j.pk,
        ),
    )
    states = {JobStatus.COMPLETED: DONE, JobStatus.INCOMPLETE: TRIED}
    stops = [_stop(j, states.get(j.status, ONGOING)) for j in visited]
    stops += [_stop(j, NEXT if n == 0 else TODO) for n, j in enumerate(ahead)]

    last = max(visited, key=lambda j: (_when(j), j.pk), default=None)
    if last is not None:
        verb = {
            JobStatus.ONGOING: "Arrived at",
            JobStatus.COMPLETED: "Finished",
            JobStatus.INCOMPLETE: "Could not finish",
        }[last.status]
        position = {
            "kind": "job",
            "lat": last.lat,
            "lng": last.lng,
            "at": _when(last),
            "job_id": last.pk,
            "label": f"{verb} {last.title}",
        }
    elif office is not None:
        position = {
            "kind": "office",
            "lat": office[0],
            "lng": office[1],
            "at": None,
            "job_id": None,
            "label": "At the office, day not started",
        }
    else:
        position = None
    return {
        "id": technician.pk,
        "name": technician.user.full_name,
        "position": position,
        "stops": stops,
    }


def live_day(*, organization, day: date | None = None, now=None):
    """Every technician with a located job on `day` (default: today on the organization's
    clock), with their stops in the order travelled, then the order still to go."""
    now = now or timezone.now()
    day = day or local_date(now, organization.timezone)
    jobs = list(
        Job.objects.for_organization(organization)
        .filter(
            scheduled_date=day,
            status__in=ON_ROUTE,
            technician__isnull=False,
            lat__isnull=False,
            lng__isnull=False,
        )
        .select_related("technician__user")
    )
    by_tech: dict[int, list] = {}
    for job in jobs:
        by_tech.setdefault(job.technician_id, []).append(job)
    office = (
        (organization.lat, organization.lng)
        if organization.lat is not None and organization.lng is not None
        else None
    )
    technicians = [
        _technician_day(by_tech_jobs[0].technician, by_tech_jobs, office)
        for by_tech_jobs in by_tech.values()
    ]
    technicians.sort(key=lambda t: (t["name"], t["id"]))
    return {"date": day, "as_of": now, "technicians": technicians, "office": office}


__all__ = ["live_day"]
