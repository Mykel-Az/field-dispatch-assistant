"""Dispatcher notifications (ADR-043).

A notification is a status change a technician made in the field (arrived, finished, could
not finish, not viable). They are read straight from the job history, so there is nothing
to keep in step with it. "Unread" means newer than the dispatcher's own notifications_seen_at.
"""

from datetime import timedelta

from django.utils import timezone

from dispatch_engine import lifecycle as lc

from ..models import CustomUser, HistoryKind, JobStatusHistory
from .jobs import NOT_VIABLE_PREFIX

WINDOW_DAYS = 7
LIMIT = 100


def _kind(row) -> str:
    if row.to_status == lc.INCOMPLETE and row.reason.startswith(NOT_VIABLE_PREFIX):
        return "not_viable"
    return row.to_status


def _rows(organization):
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    return (
        JobStatusHistory.objects.filter(
            job__organization=organization,
            kind=HistoryKind.STATUS,
            changed_by__role=CustomUser.Role.TECHNICIAN,
            created_at__gte=since,
        )
        .select_related("job", "changed_by")
        .order_by("-id")[:LIMIT]
    )


def for_dispatcher(user) -> dict:
    """{"unread": n, "groups": [{"job_id", "job_title", "items": [...]}]}, newest job first."""
    seen = user.notifications_seen_at
    groups: dict[int, dict] = {}
    unread = 0
    for row in _rows(user.organization):
        is_new = seen is None or row.created_at > seen
        unread += is_new
        group = groups.setdefault(
            row.job_id,
            {"job_id": row.job_id, "job_title": row.job.title, "items": []},
        )
        group["items"].append(
            {
                "id": row.id,
                "kind": _kind(row),
                "technician": row.changed_by.full_name or row.changed_by.email,
                "reason": row.reason.removeprefix(NOT_VIABLE_PREFIX),
                "at": row.created_at,
                "unread": is_new,
            }
        )
    return {"unread": unread, "groups": list(groups.values())}


def mark_all_read(user) -> None:
    user.notifications_seen_at = timezone.now()
    user.save(update_fields=["notifications_seen_at"])
