"""Skills an organization adds itself, beyond the preset trades (ADR-035)."""

from django.db import IntegrityError, transaction

from api.models import Skill

MIN_LENGTH = 2
MAX_LENGTH = 60


def clean_name(name: str) -> str:
    """Trim and collapse inner whitespace, so 'Pool   cleaning ' is 'Pool cleaning'."""
    return " ".join((name or "").split())


def create_skill(*, organization, name: str) -> tuple[Skill, bool]:
    """Add a skill for this organization, or return the one that already exists.

    A name is a duplicate if a preset or this organization's own skill has it, ignoring
    case, so 'plumbers' returns the preset 'Plumbers' instead of creating a look-alike.
    Returns (skill, created). Another organization's skills are never seen.
    """
    cleaned = clean_name(name)
    visible = Skill.objects.visible_to(organization)
    existing = visible.filter(name__iexact=cleaned).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():
            return Skill.objects.create(organization=organization, name=cleaned), True
    except IntegrityError:  # two people added the same name at once: keep the winner
        return visible.get(name__iexact=cleaned), False
