from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from dispatch_engine import lifecycle as lc

from .manager import AppendOnlyQuerySet, TenantQuerySet, TenantScopedModel

# Create your models here.
phone_validator = RegexValidator(
    r"^\+?[0-9\s().-]{7,20}$",
    "Enter a valid phone number (digits, spaces, + ( ) - . only).",
)


class CustomUserManager(BaseUserManager.from_queryset(TenantQuerySet)):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")

        email = self.normalize_email(email).lower()

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self.db)
        return user

    def create_superuser(
        self, email, password=None, organization=None, role="", **extra_fields
    ):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(
            email=email,
            password=password,
            organization=organization,
            role=role,
            **extra_fields,
        )


class GeocodeStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    OK = "ok", "OK"
    APPROXIMATE = "approximate", "Approximate"  # ZIP centre, street not found
    MANUAL = "manual", "Manual"  # reserved for the map pin-drop fix
    FAILED = "failed", "Failed"


class AddressMixin(models.Model):
    address = models.CharField(max_length=255, blank=True, default="")
    postal_code = models.CharField(max_length=10, blank=True, default="")
    lat = models.FloatField(blank=True, null=True)  # internal: never user-edited
    lng = models.FloatField(blank=True, null=True)
    geocode_status = models.CharField(
        max_length=12, choices=GeocodeStatus.choices, default=GeocodeStatus.PENDING
    )
    location_label = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        abstract = True


# US only for now. Jobs are scheduled in the organization's own clock.
US_TIMEZONES = [
    ("America/New_York", "Eastern"),
    ("America/Chicago", "Central"),
    ("America/Denver", "Mountain"),
    ("America/Phoenix", "Arizona (no daylight saving)"),
    ("America/Los_Angeles", "Pacific"),
    ("America/Anchorage", "Alaska"),
    ("Pacific/Honolulu", "Hawaii"),
]
DEFAULT_TIMEZONE = "America/Chicago"


class Organization(AddressMixin, models.Model):
    class ScoringStrategy(models.TextChoices):
        BALANCED = "balanced", "Balanced"
        NEAREST = "nearest", "Nearest"

    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(
        max_length=20, blank=True, default="", validators=[phone_validator]
    )

    timezone = models.CharField(
        max_length=40, choices=US_TIMEZONES, default=DEFAULT_TIMEZONE
    )
    work_start = models.TimeField(blank=True, null=True)  # in `timezone`
    work_end = models.TimeField(blank=True, null=True)
    scoring_strategy = models.CharField(
        max_length=20, choices=ScoringStrategy.choices, default=ScoringStrategy.BALANCED
    )
    max_jobs_per_tech_per_day = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(10)]
    )

    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_configured(self) -> bool:
        """Ready to schedule: located (geocoded or pinned) and working hours set."""
        return (
            self.geocode_status in ("ok", "manual")
            and self.lat is not None
            and self.lng is not None
            and self.work_start is not None
            and self.work_end is not None
        )

    def __str__(self) -> str:
        return self.name


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        HEAD_DISPATCHER = "head_dispatcher", "Head Dispatcher"
        DISPATCHER = "dispatcher", "Dispatcher"
        TECHNICIAN = "technician", "Technician"

    username = None
    first_name = None
    last_name = None
    full_name = models.CharField(max_length=150, blank=True)
    # Notifications newer than this are unread (ADR-043). Null means never opened.
    notifications_seen_at = models.DateTimeField(null=True, blank=True)
    email = models.EmailField(unique=True, verbose_name="email address")
    role = models.CharField(max_length=20, choices=Role.choices, blank=True, default="")
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="users",
        blank=True,
        null=True,
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()  # type: ignore

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_superuser=True)
                | (models.Q(organization__isnull=False) & ~models.Q(role="")),
                name="non_superuser_has_org_and_role",
            ),
            models.UniqueConstraint(Lower("email"), name="unique_lower_case_email"),
        ]

    def get_full_name(self) -> str:
        return self.full_name

    def get_short_name(self) -> str:
        return self.full_name.split(" ")[0] if self.full_name else self.email

    def save(self, *args, **kwargs):
        # Invariant 21: role and organization never change after creation.
        update_fields = kwargs.get("update_fields")
        touches = {"role", "organization", "organization_id"}
        if self.pk and (update_fields is None or touches & set(update_fields)):
            old = (
                type(self)
                .objects.filter(pk=self.pk)
                .values("role", "organization_id")
                .first()
            )
            if old and (
                old["role"] != self.role
                or old["organization_id"] != self.organization_id
            ):
                raise ValueError("role and organization cannot be changed")
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.full_name or self.email} ({self.role or 'superuser'})"


class Technician(TenantScopedModel):
    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name="technician_profile"
    )
    skills = models.ManyToManyField("Skill", related_name="technicians", blank=True)
    shift_start = models.TimeField()
    shift_end = models.TimeField()

    phone = models.CharField(
        max_length=20, blank=True, null=True, validators=[phone_validator]
    )

    def save(self, *args, **kwargs):
        # Invariant 25: a technician belongs to the same organization as its user.
        if self.organization_id != self.user.organization_id:
            raise ValueError("technician organization must equal its user's")
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.user.full_name} ({self.user.email})"


class SkillQuerySet(models.QuerySet):
    def visible_to(self, organization):
        """The preset skills everyone shares, plus this organization's own (ADR-035)."""
        return self.filter(
            models.Q(organization__isnull=True) | models.Q(organization=organization)
        )


class Skill(models.Model):
    # Null: a preset skill shared by every organization. Set: a skill this organization
    # added itself; no other organization can see or use it.
    organization = models.ForeignKey(
        "Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="skills",
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)

    objects = SkillQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                condition=models.Q(organization__isnull=True),
                name="skill_name_unique_among_presets",
            ),
            models.UniqueConstraint(
                Lower("name"),
                "organization",
                condition=models.Q(organization__isnull=False),
                name="skill_name_unique_per_organization",
            ),
        ]

    @property
    def is_custom(self) -> bool:
        return self.organization_id is not None

    def __str__(self) -> str:
        return self.name


class JobCategory(models.TextChoices):
    """The trade a job belongs to. Each has a specialist skill (CandidateSkillRule)."""

    HVAC = "hvac", "Heating & Air Conditioning"
    ELECTRICAL = "electrical", "Electricians"
    APPLIANCE = "appliance", "Appliances and Repair"
    HANDYMAN = "handyman", "Contractors & Handymen"
    PLUMBING = "plumbing", "Plumbers"
    ROOFING = "roofing", "Roofing"
    LOCKSMITH = "locksmith", "Locksmiths"
    PAINTING = "painting", "Painters"
    LANDSCAPING = "landscaping", "Landscaping"
    TREE_SERVICE = "tree_service", "Tree Services"
    CLEANING = "cleaning", "Home Cleaning"
    MOVERS = "movers", "Movers"
    # A kind of work the organization added itself (ADR-037): its skill is the job's skill.
    OTHER = "other", "Other work"


class JobComplexity(models.TextChoices):
    """Minor jobs may also go to the helper skills of the category (ADR-034)."""

    MINOR = "minor", "Minor"
    MAJOR = "major", "Major"


class JobPriority(models.TextChoices):
    """How early in the day the planner tries to place a job. It orders jobs in
    ASSIGN; it does not pick the technician (ADR-020)."""

    LOW = "low", "Low"
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"


class JobStatus(models.TextChoices):
    UNASSIGNED = lc.UNASSIGNED, "Unassigned"
    ASSIGNED = lc.ASSIGNED, "Assigned"
    ONGOING = lc.ONGOING, "Ongoing"
    COMPLETED = lc.COMPLETED, "Completed"
    INCOMPLETE = lc.INCOMPLETE, "Incomplete"
    CANCELED = lc.CANCELED, "Canceled"


class CandidateSkillRule(models.Model):  # global, like Skill
    category = models.CharField(max_length=20, choices=JobCategory.choices)
    # False: the specialist, always allowed. True: a helper, allowed only for minor jobs.
    minor_only = models.BooleanField(default=False)
    skill = models.ForeignKey(
        "Skill", on_delete=models.PROTECT, related_name="category_rules"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["category", "skill"], name="unique_category_skill"
            )
        ]


class Job(AddressMixin, TenantScopedModel):
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    customer_name = models.CharField(max_length=50)
    customer_phone = models.CharField(
        max_length=20, blank=True, null=True, validators=[phone_validator]
    )
    category = models.CharField(max_length=20, choices=JobCategory.choices)
    complexity = models.CharField(
        max_length=5, choices=JobComplexity.choices, default=JobComplexity.MAJOR
    )
    is_urgent = models.BooleanField(default=False)
    priority = models.CharField(
        max_length=10, choices=JobPriority.choices, default=JobPriority.NORMAL
    )
    status = models.CharField(
        max_length=20, choices=JobStatus.choices, default=JobStatus.UNASSIGNED
    )
    technician = models.ForeignKey(
        Technician, on_delete=models.PROTECT, related_name="jobs", blank=True, null=True
    )

    acceptable_skills = models.ManyToManyField("Skill", related_name="jobs")
    estimated_duration_minutes = models.PositiveSmallIntegerField(
        default=60, validators=[MinValueValidator(1)]
    )
    scheduled_date = models.DateField(null=True, blank=True)
    slot_start = models.DateTimeField(null=True, blank=True)
    slot_end = models.DateTimeField(null=True, blank=True)
    # False for "any time that day": the window is the opening hours, not a time
    # the customer agreed to, so the planner may place the job anywhere inside it
    # (ADR-021). Derived from how the job was entered, never typed by a client.
    slot_is_fixed = models.BooleanField(default=True)
    sequence_position = models.PositiveSmallIntegerField(null=True, blank=True)
    estimated_arrival = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    # Incomplete jobs say when they will be done, so none sits there forever (ADR-049).
    # Empty for "can't be done" jobs, which wait for a dispatcher's decision.
    follow_up_date = models.DateField(null=True, blank=True)
    # Carry-over (ADR-050): how many times the system moved this job to a later day, and
    # why it now needs a person ("Missed its appointment"...). Empty = nothing to flag.
    carried_over_count = models.PositiveSmallIntegerField(default=0)
    attention_reason = models.CharField(max_length=80, blank=True, default="")
    plan_explanation = models.JSONField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["technician"],
                condition=Q(status="ongoing"),
                name="one_ongoing_job_per_technician",
            ),  # inv 3
            # Only live stops compete for a position. Without the condition a
            # Completed job holding position 1 would block a new Assigned job
            # from taking position 1 on the same day. NULLs stay distinct.
            models.UniqueConstraint(
                fields=["technician", "scheduled_date", "sequence_position"],
                condition=Q(status__in=["assigned", "ongoing"]),
                name="unique_stop_per_technician_day",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["assigned", "ongoing"])
                | Q(technician__isnull=False),
                name="assigned_needs_technician",
            ),
            models.CheckConstraint(
                condition=~Q(status="unassigned") | Q(technician__isnull=True),
                name="unassigned_has_no_technician",
            ),  # inv 1
            models.CheckConstraint(
                condition=Q(is_urgent=True)
                | Q(slot_start__isnull=False, slot_end__isnull=False),
                name="non_urgent_has_slot",
            ),  # inv 7
            models.CheckConstraint(
                condition=Q(slot_start__isnull=True) | Q(slot_end__gt=F("slot_start")),
                name="slot_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(slot_is_fixed=True) | Q(slot_start__isnull=False),
                name="flexible_job_has_window",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["assigned", "ongoing"])
                | Q(geocode_status__in=["ok", "approximate", "manual"]),
                name="no_assignment_without_location",
            ),  # inv 16
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="job_org_status_idx"),
            models.Index(
                fields=["organization", "scheduled_date"], name="job_org_sched_idx"
            ),
            models.Index(fields=["technician"], name="job_technician_idx"),
        ]

    def save(self, *args, **kwargs):
        # Invariant 24: a job and its technician belong to the same organization.
        if (
            self.technician_id
            and self.technician.organization_id != self.organization_id
        ):
            raise ValueError("technician belongs to another organization")
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class HistoryKind(models.TextChoices):
    STATUS = "status", "Status change"
    EDIT = "edit", "Edit"


class HistorySource(models.TextChoices):
    """Who made a status change: a person on a screen, or the planner acting for
    the person who ran it. `changed_by` stays that person either way."""

    MANUAL = "manual", "A person"
    PLANNER = "planner", "The planner"


class JobStatusHistory(TenantScopedModel):
    """Append-only (invariant 15): one row per status change or edit, never edited.

    A status row has `from_status` and `to_status`. An edit row (`kind="edit"`) leaves
    both at the job's status and lists what changed in `changes`:
    `{"field": [old, new]}` (ADR-004 amendment).
    """

    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=JobStatus.choices)
    technician = models.ForeignKey(
        Technician, null=True, blank=True, on_delete=models.PROTECT
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, blank=True, null=True
    )
    reason = models.TextField(blank=True)
    source = models.CharField(
        max_length=10, choices=HistorySource.choices, default=HistorySource.MANUAL
    )
    kind = models.CharField(
        max_length=10, choices=HistoryKind.choices, default=HistoryKind.STATUS
    )
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "job status history"

    # TIME: Python-level guards only. The full-fidelity path is a Postgres
    # trigger that rejects UPDATE and DELETE on this table, so raw SQL and
    # queryset._raw_delete cannot bypass it either.
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("history rows are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("history rows are append-only")
