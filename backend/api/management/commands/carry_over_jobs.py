"""Move unfinished jobs to the next day, for every organization (ADR-050).

    python manage.py carry_over_jobs

Run it every night shortly after midnight, organization time (see docs/deployment.md).
Running it again, or late, is harmless.
"""

from django.core.management.base import BaseCommand

from api.models import Organization
from api.services.carry_over import carry_over_organization


class Command(BaseCommand):
    help = "Carry unassigned, not-reached and due follow-up jobs over to today."

    def handle(self, *args, **options):
        for organization in Organization.objects.order_by("id"):
            result = carry_over_organization(organization)
            self.stdout.write(
                f"{organization.name}: {result['moved']} moved, {result['flagged']} need a look"
            )
