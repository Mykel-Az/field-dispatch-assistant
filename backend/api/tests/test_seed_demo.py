"""The demo data builds through the real services and covers the product's features."""

import pytest
from django.core.management import call_command

from api.models import Job, Organization, Skill, Technician
from api.services import scheduling


@pytest.fixture
def seeded(db, settings):
    settings.DEBUG = True
    call_command("seed_demo", verbosity=0)
    return Organization.objects.get(name="Brightline Service Co.")


def test_every_trade_has_a_technician_except_movers(seeded):
    held = set(
        Skill.objects.filter(technicians__organization=seeded).values_list(
            "name", flat=True
        )
    )
    for trade in (
        "Plumbers",
        "Locksmiths",
        "Roofing",
        "Painters",
        "Home Cleaning",
        "Tree Services",
    ):
        assert trade in held
    assert "Movers" not in held  # on purpose: the "nobody can" demo


def test_custom_kinds_of_work_belong_to_the_organization(seeded):
    custom = Skill.objects.filter(organization=seeded)
    assert set(custom.values_list("name", flat=True)) == {
        "Pool maintenance",
        "Solar panel installation",
    }
    assert Job.objects.filter(organization=seeded, category="other").exists()


def test_durations_are_uneven_and_there_are_minor_jobs(seeded):
    minutes = set(
        Job.objects.filter(organization=seeded).values_list(
            "estimated_duration_minutes", flat=True
        )
    )
    assert {25, 85, 145, 205} <= minutes
    assert Job.objects.filter(organization=seeded, complexity="minor").exists()


def test_the_other_organization_is_still_separate(seeded):
    other = Organization.objects.exclude(pk=seeded.pk).get()
    assert not Technician.objects.filter(organization=other).exists()


def test_the_whole_week_can_be_planned(seeded):
    import datetime

    from django.utils import timezone

    from api.models import CustomUser

    actor = CustomUser.objects.get(email="dispatcher@demo.example")
    today = timezone.now().date()
    for offset in range(7):
        scheduling.generate_schedule(
            organization=seeded,
            actor=actor,
            plan_date=today + datetime.timedelta(days=offset),
        )
