import datetime
import re

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import (
    Job,
    JobComplexity,
    JobStatus,
    JobStatusHistory,
    Organization,
    Skill,
    Technician,
)
from .services import jobs as job_service
from .services import skills as skill_service
from .services.accounts import register_organization

User = get_user_model()

GENERIC_LOGIN_ERROR = "Invalid email or password."


class OrganizationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "timezone"]


class UserSerializer(serializers.ModelSerializer):
    organization = OrganizationSummarySerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "is_active",
            "organization",
        ]
        read_only_fields = fields


def _normalized_available_email(value: str) -> str:
    email = value.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        # Deliberately vague: do not reveal which organization owns the email.
        raise serializers.ValidationError("Email unavailable.")
    return email


class RegisterSerializer(serializers.Serializer):
    organization_name = serializers.CharField(max_length=255, required=True)
    email = serializers.EmailField(required=True)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        style={"input_type": "password"},
    )

    def validate_email(self, value):
        return _normalized_available_email(value)

    def create(self, validated_data):
        return register_organization(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            email=attrs["email"].strip().lower(),
            password=attrs["password"],
        )
        if user is None or user.organization_id is None:
            raise serializers.ValidationError(GENERIC_LOGIN_ERROR)
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value


@extend_schema_field(
    OpenApiTypes.INT
)  # the schema generator cannot see the dynamic queryset
class VisibleSkillField(serializers.PrimaryKeyRelatedField):
    """A skill id the caller may use: a preset, or one their own organization added.

    Another organization's skill id is refused as 'does not exist' (ADR-035).
    """

    def get_queryset(self):
        request = self.context.get("request")
        organization = getattr(getattr(request, "user", None), "organization", None)
        if organization is None:
            return Skill.objects.filter(organization__isnull=True)
        return Skill.objects.visible_to(organization)


class TechnicianInputSerializer(serializers.Serializer):
    skill_ids = VisibleSkillField(
        many=True,
        source="skills",
        allow_empty=False,
        error_messages={"empty": "Select at least one skill."},
    )
    shift_start = serializers.TimeField()
    shift_end = serializers.TimeField()

    def validate(self, attrs):
        if attrs["shift_end"] <= attrs["shift_start"]:
            raise serializers.ValidationError("shift_end must be after shift_start.")
        return attrs


class SkillSerializer(serializers.ModelSerializer):
    is_custom = serializers.BooleanField(read_only=True)

    class Meta:
        model = Skill
        fields = ["id", "name", "description", "is_custom"]
        read_only_fields = fields


class SkillCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=skill_service.MAX_LENGTH * 2)

    def validate_name(self, value):
        cleaned = skill_service.clean_name(value)
        if not skill_service.MIN_LENGTH <= len(cleaned) <= skill_service.MAX_LENGTH:
            raise serializers.ValidationError(
                f"Use {skill_service.MIN_LENGTH} to {skill_service.MAX_LENGTH} characters."
            )
        return cleaned


class TechnicianDetailSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    skills = SkillSerializer(many=True, read_only=True)

    class Meta:
        model = Technician
        fields = [
            "id",
            "user",
            "skills",
            "shift_start",
            "shift_end",
            "phone",
        ]
        read_only_fields = fields


class TechnicianUpdateSerializer(serializers.ModelSerializer):
    """PATCH /technicians/{id}/. No user, organization or coordinates here."""

    skill_ids = VisibleSkillField(
        many=True,
        source="skills",
        required=False,
        allow_empty=False,
        error_messages={"empty": "Select at least one skill."},
    )

    class Meta:
        model = Technician
        fields = ["skill_ids", "shift_start", "shift_end", "phone"]

    def validate(self, attrs):
        # PATCH may send only one of the two, so fall back to the stored value.
        start = attrs.get("shift_start", self.instance.shift_start)
        end = attrs.get("shift_end", self.instance.shift_end)
        if end <= start:
            raise serializers.ValidationError("shift_end must be after shift_start.")
        return attrs


class StaffCreateSerializer(serializers.Serializer):
    """Input for POST /users/. There is deliberately no `organization` field."""

    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        style={"input_type": "password"},
    )
    full_name = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=User.Role.choices)
    technician = TechnicianInputSerializer(required=False)

    def validate_email(self, value):
        return _normalized_available_email(value)

    def validate(self, attrs):
        is_technician = attrs["role"] == User.Role.TECHNICIAN
        if is_technician and "technician" not in attrs:
            raise serializers.ValidationError(
                {"technician": "Required when role is technician."}
            )
        if not is_technician and "technician" in attrs:
            raise serializers.ValidationError(
                {"technician": "Only allowed when role is technician."}
            )
        return attrs


class UserUpdateSerializer(serializers.Serializer):
    """PATCH /users/{id}/ accepts full_name only; anything else is a 400."""

    full_name = serializers.CharField(max_length=150)

    def validate(self, attrs):
        extra = set(self.initial_data) - set(self.fields)
        if extra:
            raise serializers.ValidationError(
                {name: "This field cannot be changed." for name in sorted(extra)}
            )
        return attrs


class SetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(
        write_only=True, validators=[validate_password]
    )


class OrganizationSerializer(serializers.ModelSerializer):
    is_configured = serializers.BooleanField(read_only=True)
    # Required on PATCH: the version the client last saw (optimistic locking).
    version = serializers.IntegerField(min_value=1)

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "address",
            "lat",
            "lng",
            "geocode_status",
            "timezone",
            "work_start",
            "work_end",
            "scoring_strategy",
            "max_jobs_per_tech_per_day",
            "is_configured",
            "version",
        ]
        read_only_fields = ["id", "geocode_status"]
        extra_kwargs = {
            "lat": {"min_value": -90, "max_value": 90},
            "lng": {"min_value": -180, "max_value": 180},
        }

    def validate(self, attrs):
        if self.partial and "version" not in attrs:
            raise serializers.ValidationError({"version": "This field is required."})
        start = attrs.get("work_start", self.instance and self.instance.work_start)
        end = attrs.get("work_end", self.instance and self.instance.work_end)
        if start and end and end <= start:
            raise serializers.ValidationError("work_end must be after work_start.")
        return attrs


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()


ZIP_PATTERN = re.compile(r"^\d{5}(-\d{4})?$")


class SkillBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ["id", "name"]
        read_only_fields = fields


class JobTechnicianSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = Technician
        fields = ["id", "full_name"]
        read_only_fields = fields


class JobSerializer(serializers.ModelSerializer):
    """The list row. No lat/lng on purpose: nobody types or reads coordinates."""

    technician = JobTechnicianSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Job
        fields = [
            "id",
            "title",
            "customer_name",
            "address",
            "postal_code",
            "category",
            "complexity",
            "is_urgent",
            "priority",
            "status",
            "technician",
            "scheduled_date",
            "slot_start",
            "slot_end",
            "slot_is_fixed",
            "geocode_status",
            "location_label",
            "follow_up_date",
            "carried_over_count",
            "attention_reason",
        ]
        read_only_fields = fields


class JobActorSerializer(serializers.ModelSerializer):
    """Who made a change. A system action has no actor (changed_by is null)."""

    class Meta:
        model = User
        fields = ["id", "full_name"]
        read_only_fields = fields


class JobHistorySerializer(serializers.ModelSerializer):
    changed_by = JobActorSerializer(read_only=True, allow_null=True)

    class Meta:
        model = JobStatusHistory
        fields = [
            "id",
            "from_status",
            "to_status",
            "reason",
            "changed_by",
            "source",
            "kind",
            "changes",
            "created_at",
        ]
        read_only_fields = fields


class JobDetailSerializer(JobSerializer):
    acceptable_skills = SkillBriefSerializer(many=True, read_only=True)
    history = JobHistorySerializer(many=True, read_only=True)

    class Meta(JobSerializer.Meta):
        fields = [
            *JobSerializer.Meta.fields,
            "description",
            "customer_phone",
            "estimated_duration_minutes",
            "lat",  # only the detail: the location panel draws the pin
            "lng",
            "acceptable_skills",
            "version",
            "created_at",
            "history",
        ]
        read_only_fields = fields


class _JobInputMixin:
    """Validation shared by create and PATCH."""

    def validate_postal_code(self, value):
        if not ZIP_PATTERN.match(value):
            raise serializers.ValidationError(
                "Enter a ZIP code like 12345 or 12345-6789."
            )
        return value

    @staticmethod
    def _check_slot(start, end, is_urgent):
        if (start is None) != (end is None):
            raise serializers.ValidationError(
                {
                    "slot_end"
                    if start
                    else "slot_start": "Give both slot times or neither."
                }
            )
        if start is None and not is_urgent:
            raise serializers.ValidationError(
                {"slot_start": "Required unless the job is urgent."}
            )
        if start is not None and end <= start:
            raise serializers.ValidationError(
                {"slot_end": "slot_end must be after slot_start."}
            )

    @staticmethod
    def _resolve_window(attrs, *, organization, is_urgent):
        """One of three ways to say when: a time window (fixed), `any_time_on` a
        day (the opening hours, movable), or neither for an urgent job.
        `slot_is_fixed` is worked out here, never taken from the client."""
        day = attrs.pop("any_time_on", None)
        if day is None:
            if attrs.get("slot_start") is not None:
                attrs["slot_is_fixed"] = True  # a time was given, so it is fixed again
            return
        if is_urgent:
            raise serializers.ValidationError(
                {"any_time_on": "An urgent job is planned from now, not for a day."}
            )
        if attrs.get("slot_start") is not None or attrs.get("slot_end") is not None:
            raise serializers.ValidationError(
                {"any_time_on": "Give a time window or any time that day, not both."}
            )
        try:
            start, end = job_service.opening_window(organization, day)
        except job_service.OpeningHoursMissing as exc:
            raise serializers.ValidationError({"any_time_on": str(exc)}) from exc
        attrs.update(slot_start=start, slot_end=end, slot_is_fixed=False)

    @staticmethod
    def _scheduled_date(start, organization):
        """The day the job is for, on the organization's clock (an urgent job
        with no slot is for today there)."""
        return job_service.local_date(start, organization.timezone)


class JobCreateSerializer(_JobInputMixin, serializers.ModelSerializer):
    """POST /jobs/. No organization, status, technician, version or lat/lng."""

    skill_ids = VisibleSkillField(
        many=True,
        source="acceptable_skills",
        required=False,
    )
    any_time_on = serializers.DateField(
        write_only=True,
        required=False,
        help_text="A day the customer is free all day. Instead of slot_start and slot_end.",
    )

    class Meta:
        model = Job
        fields = [
            "title",
            "description",
            "customer_name",
            "customer_phone",
            "category",
            "complexity",
            "is_urgent",
            "priority",
            "address",
            "postal_code",
            "slot_start",
            "slot_end",
            "any_time_on",
            "estimated_duration_minutes",
            "skill_ids",
        ]
        extra_kwargs = {
            "address": {"required": True, "allow_blank": False},
            "postal_code": {"required": True, "allow_blank": False},
            "estimated_duration_minutes": {"min_value": 1, "max_value": 1440},
        }

    def validate(self, attrs):
        is_urgent = attrs.get("is_urgent", False)
        organization = self.context["request"].user.organization
        self._resolve_window(attrs, organization=organization, is_urgent=is_urgent)
        start, end = attrs.get("slot_start"), attrs.get("slot_end")
        self._check_slot(start, end, is_urgent)
        skills = attrs.pop("acceptable_skills", None) or job_service.default_skills_for(
            attrs["category"], attrs.get("complexity", JobComplexity.MAJOR)
        )
        if not skills:
            raise serializers.ValidationError(
                {"skill_ids": "Select at least one skill."}
            )
        attrs["skills"] = skills
        attrs["scheduled_date"] = self._scheduled_date(start, organization)
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        return job_service.create_job(
            organization=request.user.organization,
            actor=request.user,
            **validated_data,
        )


class JobUpdateSerializer(_JobInputMixin, serializers.ModelSerializer):
    """PATCH /jobs/{id}/. `version` is required. Status and technician never change here."""

    version = serializers.IntegerField(min_value=1)
    skill_ids = VisibleSkillField(
        many=True,
        source="acceptable_skills",
        required=False,
        allow_empty=False,
        error_messages={"empty": "Select at least one skill."},
    )
    any_time_on = serializers.DateField(
        write_only=True,
        required=False,
        help_text="A day the customer is free all day. Instead of slot_start and slot_end.",
    )

    class Meta:
        model = Job
        fields = [
            "title",
            "description",
            "customer_name",
            "customer_phone",
            "category",
            "complexity",
            "is_urgent",
            "priority",
            "address",
            "postal_code",
            "slot_start",
            "slot_end",
            "any_time_on",
            "estimated_duration_minutes",
            "skill_ids",
            "version",
        ]
        extra_kwargs = {
            "address": {"allow_blank": False},
            "postal_code": {"allow_blank": False},
            "estimated_duration_minutes": {"min_value": 1, "max_value": 1440},
        }

    def validate(self, attrs):
        extra = set(self.initial_data) - set(self.fields)
        if extra:
            raise serializers.ValidationError(
                {name: "This field cannot be changed here." for name in sorted(extra)}
            )
        if "version" not in attrs:
            raise serializers.ValidationError({"version": "This field is required."})
        job = self.instance
        is_urgent = attrs.get("is_urgent", job.is_urgent)
        self._resolve_window(attrs, organization=job.organization, is_urgent=is_urgent)
        start = attrs.get("slot_start", job.slot_start)
        end = attrs.get("slot_end", job.slot_end)
        self._check_slot(start, end, is_urgent)
        if {"slot_start", "slot_end", "is_urgent"} & set(attrs):
            attrs["scheduled_date"] = self._scheduled_date(start, job.organization)
        if "acceptable_skills" in attrs:
            attrs["skills"] = attrs.pop("acceptable_skills")
        return attrs


class JobCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class JobAssignSerializer(serializers.Serializer):
    technician_id = serializers.IntegerField(min_value=1)
    version = serializers.IntegerField(min_value=1)


class JobForceAssignSerializer(serializers.Serializer):
    """POST /jobs/{id}/force-assign/. `dry_run` asks what would be bumped, and writes nothing."""

    technician_id = serializers.IntegerField(min_value=1)
    version = serializers.IntegerField(min_value=1)
    dry_run = serializers.BooleanField(required=False, default=False)


class ForceAssignResultSerializer(serializers.Serializer):
    job = JobDetailSerializer()
    bumped_job_ids = serializers.ListField(child=serializers.IntegerField())
    estimated_arrival = serializers.DateTimeField()
    sla_label = serializers.CharField()
    slack_minutes = serializers.FloatField()
    dry_run = serializers.BooleanField()


class TechnicianJobSerializer(serializers.ModelSerializer):
    """What a technician sees of their own job: what they need in the field, and
    nothing the office uses to run the plan (no history, version or explanation)."""

    class Meta:
        model = Job
        fields = [
            "id",
            "title",
            "customer_name",
            "customer_phone",
            "address",
            "postal_code",
            "description",
            "category",
            "is_urgent",
            "priority",
            "status",
            "scheduled_date",
            "slot_start",
            "slot_end",
            "slot_is_fixed",
            "estimated_arrival",
            "estimated_duration_minutes",
            "sequence_position",
            "lat",
            "lng",
            "arrived_at",
            "completed_at",
            "follow_up_date",
            "carried_over_count",
            "attention_reason",
        ]
        read_only_fields = fields


class TechnicianJobsQuerySerializer(serializers.Serializer):
    """GET /technician/me/jobs/. `date` defaults to today on the organization's clock."""

    date = serializers.DateField(required=False)


class TechnicianNotViableSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class TechnicianIncompleteSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    # The day it will be done. Required: an incomplete job never just hangs (ADR-049).
    follow_up_date = serializers.DateField()


class JobCloseSerializer(serializers.Serializer):
    """A dispatcher closes an Ongoing job the technician left open."""

    version = serializers.IntegerField(min_value=1)
    outcome = serializers.CharField()
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)
    follow_up_date = serializers.DateField(required=False, allow_null=True)

    def validate_outcome(self, value):
        if value not in ("completed", "incomplete"):
            raise serializers.ValidationError('Use "completed" or "incomplete".')
        return value

    def validate(self, attrs):
        if attrs["outcome"] == "incomplete":
            if not attrs.get("reason", "").strip():
                raise serializers.ValidationError(
                    {"reason": "Say why it was not finished."}
                )
            if attrs.get("follow_up_date") is None:
                raise serializers.ValidationError(
                    {"follow_up_date": "Say which day it will be done."}
                )
        return attrs


class JobFollowUpSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)
    follow_up_date = serializers.DateField()


class JobUnassignSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)


MAX_PLAN_DAYS_AHEAD = 7  # the week-ahead lookahead (ADR-010)


class ScheduleGenerateSerializer(serializers.Serializer):
    """POST /schedule/generate/. `date` defaults to today on the organization's clock."""

    date = serializers.DateField(required=False)
    # Plan again the jobs the planner placed (ADR-026); hand-assigned jobs stay.
    replan = serializers.BooleanField(required=False, default=False)

    def validate_date(self, value):
        organization = self.context["request"].user.organization
        today = job_service.local_date(None, organization.timezone)
        if value < today:
            raise serializers.ValidationError("Cannot plan a day that has passed.")
        if value > today + datetime.timedelta(days=MAX_PLAN_DAYS_AHEAD):
            raise serializers.ValidationError(
                f"Cannot plan more than {MAX_PLAN_DAYS_AHEAD} days ahead."
            )
        return value


class ScheduleQuerySerializer(serializers.Serializer):
    """GET /schedule/. Any day may be looked at, past ones included."""

    date = serializers.DateField(required=False)


class PlanReasonSerializer(serializers.Serializer):
    """One structured reason: a code and the numbers behind it."""

    code = serializers.CharField()
    facts = serializers.DictField()


class PlannedJobSerializer(serializers.Serializer):
    job_id = serializers.IntegerField()
    technician_id = serializers.IntegerField()
    estimated_arrival = serializers.DateTimeField(allow_null=True)
    sla_label = serializers.CharField()
    slack_minutes = serializers.FloatField()
    reasons = PlanReasonSerializer(many=True)
    sentence = serializers.CharField()
    placed_by = serializers.ChoiceField(choices=["planner", "manual"])


class UnplannedJobSerializer(serializers.Serializer):
    job_id = serializers.IntegerField()
    reasons = PlanReasonSerializer(many=True)
    sentence = serializers.CharField()


class SkippedJobSerializer(serializers.Serializer):
    job_id = serializers.IntegerField()
    code = serializers.CharField()
    sentence = serializers.CharField()


class ScheduleResultSerializer(serializers.Serializer):
    plan_date = serializers.DateField()
    assigned = PlannedJobSerializer(many=True)
    unassigned = UnplannedJobSerializer(many=True)
    skipped = SkippedJobSerializer(many=True)


class GeocodeLookupSerializer(serializers.Serializer):
    address = serializers.CharField(max_length=255, allow_blank=True, default="")
    postal_code = serializers.CharField(max_length=10, allow_blank=True, default="")

    def validate(self, attrs):
        if not (attrs["address"].strip() or attrs["postal_code"].strip()):
            raise serializers.ValidationError("Enter an address or a ZIP code.")
        return attrs


class GeocodeResultSerializer(serializers.Serializer):
    status = serializers.CharField()  # a GeocodeStatus value
    lat = serializers.FloatField(allow_null=True)
    lng = serializers.FloatField(allow_null=True)
    label = serializers.CharField(allow_blank=True)


class JobPinSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    version = serializers.IntegerField(min_value=1)


class MapJobSerializer(serializers.ModelSerializer):
    """One pin. Deliberately thin: the map polls this, so no text, no history.

    `sequence_position` is the stop number on the technician's day; the map joins the
    stops of one technician and day, in this order, into a route line.
    """

    class Meta:
        model = Job
        fields = [
            "id",
            "lat",
            "lng",
            "status",
            "technician_id",
            "is_urgent",
            "scheduled_date",
            "sequence_position",
        ]
        read_only_fields = fields


class JobFilterSerializer(serializers.Serializer):
    """Query string for GET /jobs/. Bad values are a 400, not silently ignored."""

    # Filters combine (AND). `status` and `technician` may repeat:
    # ?status=assigned&status=ongoing&technician=3&technician=5.
    status = serializers.MultipleChoiceField(choices=JobStatus.choices, required=False)
    scheduled_date = serializers.DateField(required=False)
    technician = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False
    )
    # Part of the title, any case: "boiler" finds "Boiler service - Elm St".
    search = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def filter(self, queryset):
        """Apply the validated filters to a Job queryset."""
        data = self.validated_data
        if data.get("status"):
            queryset = queryset.filter(status__in=data["status"])
        if "scheduled_date" in data:
            queryset = queryset.filter(scheduled_date=data["scheduled_date"])
        if data.get("technician"):
            queryset = queryset.filter(technician_id__in=data["technician"])
        if data.get("search", "").strip():
            queryset = queryset.filter(title__icontains=data["search"].strip())
        return queryset


class PlanMetricsSerializer(serializers.Serializer):
    jobs = serializers.IntegerField()
    unplaced = serializers.IntegerField()
    sla_breaches = serializers.IntegerField()
    late_minutes = serializers.IntegerField()
    travel_miles = serializers.FloatField()
    min_jobs = serializers.IntegerField()
    max_jobs = serializers.IntegerField()
    workload_spread = serializers.IntegerField()


class DayMetricsSerializer(serializers.Serializer):
    plan_date = serializers.DateField()
    jobs = serializers.IntegerField()
    in_queue = serializers.IntegerField()
    plan = PlanMetricsSerializer()
    baseline = PlanMetricsSerializer()


class AvailableSlotSerializer(serializers.Serializer):
    date = serializers.DateField()
    technician_id = serializers.IntegerField()
    technician = serializers.CharField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()


class JobCategoryInfoSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()
    major_skill_ids = serializers.ListField(child=serializers.IntegerField())
    minor_skill_ids = serializers.ListField(child=serializers.IntegerField())


class DashboardTechnicianSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    jobs = serializers.IntegerField()
    done = serializers.IntegerField()
    minutes = serializers.IntegerField()


class DashboardAttentionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    status = serializers.CharField()
    priority = serializers.CharField()
    customer_name = serializers.CharField()
    # Why it needs a look, in words ("Follow-up 2 Dec", "Left ongoing since 29 Nov").
    note = serializers.CharField(allow_blank=True)


class DashboardDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    jobs = serializers.IntegerField()
    unassigned = serializers.IntegerField()


class DashboardSerializer(serializers.Serializer):
    date = serializers.DateField()
    total = serializers.IntegerField()
    counts = serializers.DictField(child=serializers.IntegerField())
    urgent_waiting = serializers.IntegerField()
    technicians = DashboardTechnicianSerializer(many=True)
    attention = DashboardAttentionSerializer(many=True)
    week = DashboardDaySerializer(many=True)


class LiveStopSerializer(serializers.Serializer):
    job_id = serializers.IntegerField()
    title = serializers.CharField()
    status = serializers.CharField()
    # done, tried (could not finish), ongoing, next, todo
    state = serializers.CharField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    arrived_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    estimated_arrival = serializers.DateTimeField(allow_null=True)


class LivePositionSerializer(serializers.Serializer):
    """Last logged action, not GPS: `kind` is "job" or "office"."""

    kind = serializers.CharField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    at = serializers.DateTimeField(allow_null=True)
    job_id = serializers.IntegerField(allow_null=True)
    label = serializers.CharField()


class LiveTechnicianSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    position = LivePositionSerializer(allow_null=True)
    stops = LiveStopSerializer(many=True)


class LiveOfficeSerializer(serializers.Serializer):
    lat = serializers.FloatField()
    lng = serializers.FloatField()


class LiveDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    as_of = serializers.DateTimeField()
    office = LiveOfficeSerializer(allow_null=True)
    technicians = LiveTechnicianSerializer(many=True)


class DashboardQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    week_from = serializers.DateField(required=False)
