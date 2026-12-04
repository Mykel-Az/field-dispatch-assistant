import logging
from collections import defaultdict

from django.contrib.auth import login, logout, update_session_auth_hash
from django.db import transaction
from django.db.models import F, Prefetch, Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .adapters import OrganizationNotConfigured
from .exceptions import Conflict
from .mixins import TenantScopedViewMixin
from .models import (
    CandidateSkillRule,
    GeocodeStatus,
    Job,
    JobCategory,
    JobStatus,
    JobStatusHistory,
    Organization,
    Skill,
    Technician,
)
from .permissions import (
    IsDispatcher,
    IsHeadDispatcher,
    IsSignedInMember,
    IsTechnician,
)
from .serializers import (
    GENERIC_LOGIN_ERROR,
    AvailableSlotSerializer,
    ChangePasswordSerializer,
    DashboardQuerySerializer,
    DashboardSerializer,
    DayMetricsSerializer,
    ForceAssignResultSerializer,
    GeocodeLookupSerializer,
    GeocodeResultSerializer,
    HealthSerializer,
    JobAssignSerializer,
    JobCancelSerializer,
    JobCategoryInfoSerializer,
    JobCloseSerializer,
    JobCreateSerializer,
    JobDetailSerializer,
    JobFilterSerializer,
    JobFollowUpSerializer,
    JobForceAssignSerializer,
    JobPinSerializer,
    JobSerializer,
    JobUnassignSerializer,
    JobUpdateSerializer,
    LiveDaySerializer,
    LoginSerializer,
    MapJobSerializer,
    OrganizationSerializer,
    RegisterSerializer,
    ScheduleGenerateSerializer,
    ScheduleQuerySerializer,
    ScheduleResultSerializer,
    SetPasswordSerializer,
    SkillCreateSerializer,
    SkillSerializer,
    StaffCreateSerializer,
    TechnicianDetailSerializer,
    TechnicianIncompleteSerializer,
    TechnicianJobSerializer,
    TechnicianJobsQuerySerializer,
    TechnicianNotViableSerializer,
    TechnicianUpdateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from .services import accounts, dashboard, live_map, locations, scheduling
from .services import jobs as job_service
from .services import skills as skill_service
from .services.accounts import (
    CannotChangeOwnPasswordHereError,
    EmailUnavailableError,
    HasOngoingJobError,
    LastHeadError,
    User,
)
from .versioning import check_and_bump_version


@extend_schema(responses=HealthSerializer)
@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """
    Health check endpoint to verify the API is running.
    """
    return Response({"status": "ok"}, status=status.HTTP_200_OK)


@extend_schema(responses={204: None})
@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def get_csrf_token(request):
    """Get a CSRF token. Responds with 204 No Content."""
    return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = serializer.save()
        except EmailUnavailableError:
            raise ValidationError(
                {"email": ["Email unavailable."]}
            ) from None  # why from None
        login(request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        serialzer = LoginSerializer(
            data=request.data, context={"request": request._request}
        )
        if not serialzer.is_valid():
            return Response(
                {"detail": GENERIC_LOGIN_ERROR}, status=status.HTTP_400_BAD_REQUEST
            )
        user = serialzer.validated_data["user"]
        login(request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsSignedInMember]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsSignedInMember]

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsSignedInMember]

    @extend_schema(request=ChangePasswordSerializer, responses={204: None})
    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserViewSet(
    TenantScopedViewMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Head dispatchers manage the users of their own organization."""

    queryset = User.objects.order_by("full_name", "id")
    permission_classes = [IsHeadDispatcher]
    serializer_class = UserSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        is_active = self.request.query_params.get("is_active")
        if is_active in ("true", "false"):
            qs = qs.filter(is_active=(is_active == "true"))
        return qs

    @extend_schema(request=StaffCreateSerializer, responses={201: UserSerializer})
    def create(self, request):
        serializer = StaffCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        try:
            user = accounts.create_staff_user(
                creator=request.user, **serializer.validated_data
            )
        except EmailUnavailableError:
            raise ValidationError({"email": ["Email unavailable."]}) from None
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=UserUpdateSerializer, responses=UserSerializer)
    def partial_update(self, request, pk=None):
        user = self.get_object()  # 404 for another organization
        serializer = UserUpdateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user.full_name = serializer.validated_data["full_name"]
        user.save(update_fields=["full_name"])
        return Response(UserSerializer(user).data)

    @extend_schema(request=None, responses=UserSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        target = self.get_object()
        try:
            target = accounts.deactivate_user(actor=request.user, target=target)
        except LastHeadError:
            raise Conflict(
                "An organization needs at least one active head dispatcher.",
                code="last_head",
            ) from None
        except HasOngoingJobError:
            raise Conflict(
                "This technician has a job in progress. Finish or reassign it first.",
                code="has_ongoing_job",
            ) from None
        return Response(UserSerializer(target).data)

    @extend_schema(request=None, responses=UserSerializer)
    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        target = self.get_object()
        target = accounts.reactivate_user(actor=request.user, target=target)
        return Response(UserSerializer(target).data)

    @extend_schema(request=SetPasswordSerializer, responses={204: None})
    @action(detail=True, methods=["post"], url_path="set-password")
    def set_password(self, request, pk=None):
        target = self.get_object()
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            accounts.set_password(
                actor=request.user,
                target=target,
                new_password=serializer.validated_data["new_password"],
            )
        except CannotChangeOwnPasswordHereError:
            raise ValidationError(
                {"detail": "Use /auth/change-password/ for your own password."}
            ) from None
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationView(generics.RetrieveUpdateAPIView):
    """The requester's own organization. There is no id in the URL on purpose."""

    serializer_class = OrganizationSerializer
    permission_classes = [IsDispatcher]  # read: dispatcher and head
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsHeadDispatcher()]  # write: head only
        return super().get_permissions()

    def get_object(self):
        return self.request.user.organization

    @staticmethod
    def _refuse_zone_change_while_jobs_are_live(org, data):
        """ADR-024: the time zone cannot change while a job is Assigned or Ongoing.

        Those jobs are already planned and some are under way, on the clock the
        technicians and the customers were given. The dispatcher finishes or unassigns
        them first. Raising here rolls the whole update back (name, hours and all).

        TIME: the check and the save are one transaction on the organization row, but
        an assignment does not lock that row, so a job assigned in the same instant
        could slip past. Full-fidelity: lock the organization row (shared) in
        `transition` when a job becomes Assigned, taking care over lock order.
        """
        if "timezone" not in data or data["timezone"] == org.timezone:
            return
        live = Job.objects.filter(
            organization=org, status__in=[JobStatus.ASSIGNED, JobStatus.ONGOING]
        ).count()
        if live:
            noun = "job is" if live == 1 else "jobs are"
            # `code` is also in the body: the page tells this 409 from a stale-version one by it.
            message = (
                f"The time zone cannot change while {live} {noun} assigned or in "
                "progress. Finish or unassign them first."
            )
            raise Conflict(
                {"detail": message, "code": "timezone_locked"},
                code="timezone_locked",
            )

    def perform_update(self, serializer):  # race conditions
        with transaction.atomic():
            org = Organization.objects.select_for_update().get(
                pk=serializer.instance.pk
            )
            data = dict(serializer.validated_data)
            check_and_bump_version(org, data.pop("version"))
            serializer.instance = org
            self._refuse_zone_change_while_jobs_are_live(org, data)
            if data.get("lat") is not None and data.get("lng") is not None:
                data["geocode_status"] = GeocodeStatus.MANUAL
            # Jobs follow the clock: a new zone moves their days, new opening
            # hours move the window of "any time that day" jobs.
            clock_changed = any(
                f in data and data[f] != getattr(org, f)
                for f in ("timezone", "work_start", "work_end")
            )
            for field, value in data.items():
                setattr(org, field, value)
            org.save()
            if clock_changed:
                job_service.rederive_dates(org)


class TechnicianViewSet(
    TenantScopedViewMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Dispatchers and heads read technicians; only heads edit them."""

    queryset = (
        Technician.objects.select_related("user__organization")
        .prefetch_related("skills")
        .order_by("user__full_name", "id")
    )
    permission_classes = [IsDispatcher]
    serializer_class = TechnicianDetailSerializer
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        if self.action == "partial_update":
            return [IsHeadDispatcher()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "partial_update":
            return TechnicianUpdateSerializer
        return TechnicianDetailSerializer

    @extend_schema(
        request=TechnicianUpdateSerializer, responses=TechnicianDetailSerializer
    )
    def partial_update(self, request, *args, **kwargs):
        technician = self.get_object()  # scoped queryset: another org's id -> 404
        serializer = self.get_serializer(technician, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(TechnicianDetailSerializer(technician).data)


class SkillViewSet(generics.ListCreateAPIView):
    """The preset skills plus this organization's own; POST adds one of its own (ADR-035)."""

    serializer_class = SkillSerializer
    permission_classes = [IsDispatcher]
    pagination_class = None  # Disable pagination for this view

    def get_queryset(self):
        return Skill.objects.visible_to(self.request.user.organization)

    @extend_schema(
        request=SkillCreateSerializer,
        responses={200: SkillSerializer, 201: SkillSerializer},
    )
    def post(self, request, *args, **kwargs):
        """Add a skill. A name that already exists (any case) returns that skill with 200."""
        serializer = SkillCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        skill, created = skill_service.create_skill(
            organization=request.user.organization,
            name=serializer.validated_data["name"],
        )
        return Response(
            SkillSerializer(skill).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class JobCategoriesView(APIView):
    """Each category, with the skills that may do a major job and a minor one (ADR-034)."""

    permission_classes = [IsDispatcher]

    @extend_schema(responses=JobCategoryInfoSerializer(many=True))
    def get(self, request):
        rules = CandidateSkillRule.objects.values_list(
            "category", "skill_id", "minor_only"
        )
        major, minor = defaultdict(list), defaultdict(list)
        for category, skill_id, minor_only in sorted(rules):
            (minor if minor_only else major)[category].append(skill_id)
        data = [
            {
                "value": c.value,
                "label": c.label,
                "major_skill_ids": major[c.value],
                # a minor job accepts the specialist too
                "minor_skill_ids": major[c.value] + minor[c.value],
            }
            for c in JobCategory
        ]
        return Response(JobCategoryInfoSerializer(data, many=True).data)


DETAIL_ACTIONS = {"retrieve", "create", "partial_update", "cancel"}


class JobPagination(PageNumberPagination):
    """The Jobs list shows 20 to a page (the global default stays 50)."""

    page_size = 20


class JobViewSet(
    TenantScopedViewMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Dispatchers and heads manage jobs. There is no DELETE: terminal jobs
    stay for the audit trail. Technicians get their own endpoint in Sprint 2."""

    queryset = Job.objects.select_related("technician__user").order_by(
        "-is_urgent", "scheduled_date", "slot_start", "id"
    )
    permission_classes = [IsDispatcher]
    serializer_class = JobSerializer
    pagination_class = JobPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action in DETAIL_ACTIONS:
            return qs.prefetch_related(
                "acceptable_skills",
                Prefetch(
                    "history",
                    queryset=JobStatusHistory.objects.select_related("changed_by"),
                ),
            )
        if self.action == "list":
            filters = JobFilterSerializer(data=self.request.query_params)
            filters.is_valid(raise_exception=True)
            qs = filters.filter(qs)
        return qs

    def get_serializer_class(self):
        if self.action in DETAIL_ACTIONS:
            return JobDetailSerializer
        return JobSerializer

    def _detail(self, job, status_code=status.HTTP_200_OK):
        fresh = self.get_queryset().get(pk=job.pk)
        return Response(JobDetailSerializer(fresh).data, status=status_code)

    @extend_schema(
        parameters=[JobFilterSerializer],
        responses=JobSerializer(many=True),
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=JobCreateSerializer, responses={201: JobDetailSerializer})
    def create(self, request, *args, **kwargs):
        serializer = JobCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        job = serializer.save()
        return self._detail(job, status.HTTP_201_CREATED)

    @extend_schema(request=JobUpdateSerializer, responses=JobDetailSerializer)
    def partial_update(self, request, pk=None):
        job = self.get_object()  # 404 for another organization
        serializer = JobUpdateSerializer(
            job, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            updated = job_service.update_job(
                job=job, client_version=data.pop("version"), actor=request.user, **data
            )
        except job_service.JobNotEditable:
            raise Conflict(
                "This job is already planned. Unassign it before changing its "
                "address, time or skills.",
                code="job_not_editable",
            ) from None
        return self._detail(updated)

    @extend_schema(request=JobCloseSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        """Close an Ongoing job the technician left open (ADR-049)."""
        job = self.get_object()
        serializer = JobCloseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            closed = job_service.close_job(
                job=job,
                actor=request.user,
                outcome=data["outcome"],
                reason=data.get("reason", ""),
                follow_up_date=data.get("follow_up_date"),
                client_version=data["version"],
            )
        except job_service.IllegalJobTransition:
            raise Conflict(
                f"A {job.status} job cannot be closed.", code="illegal_transition"
            ) from None
        except job_service.FollowUpInvalid as error:
            raise ValidationError({"follow_up_date": [str(error)]}) from None
        if closed.technician_id:
            _reestimate(closed.technician, closed)
        return self._detail(closed)

    @extend_schema(request=JobFollowUpSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"], url_path="follow-up")
    def follow_up(self, request, pk=None):
        """Change the day an Incomplete job will be done."""
        job = self.get_object()
        serializer = JobFollowUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = job_service.set_follow_up(
                job=job,
                actor=request.user,
                follow_up_date=serializer.validated_data["follow_up_date"],
                client_version=serializer.validated_data["version"],
            )
        except job_service.IllegalJobTransition:
            raise Conflict(
                "Only an incomplete job has a follow-up day.", code="illegal_transition"
            ) from None
        except job_service.FollowUpInvalid as error:
            raise ValidationError({"follow_up_date": [str(error)]}) from None
        return self._detail(updated)

    @extend_schema(request=JobCancelSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        job = self.get_object()
        serializer = JobCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            canceled = job_service.cancel_job(
                job=job, actor=request.user, reason=serializer.validated_data["reason"]
            )
        except job_service.IllegalJobTransition:
            raise Conflict(
                f"A {job.status} job cannot be canceled.", code="illegal_transition"
            ) from None
        return self._detail(canceled)

    @extend_schema(request=JobAssignSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        """Manually give an unassigned job to a technician (the planner will do this
        automatically later; a dispatcher can always override it)."""
        job = self.get_object()
        serializer = JobAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        technician = (
            Technician.objects.for_organization(request.user.organization)
            .select_related("user")
            .filter(pk=serializer.validated_data["technician_id"])
            .first()
        )
        if technician is None:
            raise ValidationError({"technician_id": "Unknown technician."})
        if not technician.user.is_active:
            raise Conflict(
                "That technician is deactivated.", code="technician_inactive"
            )
        try:
            updated = job_service.transition(
                job,
                "assigned",
                request.user,
                technician=technician,
                client_version=serializer.validated_data["version"],
            )
        except job_service.IllegalJobTransition:
            raise Conflict(
                f"A {job.status} job cannot be assigned.", code="illegal_transition"
            ) from None
        except job_service.LocationRequired:
            raise Conflict(
                "Set the job's location before assigning it.", code="location_required"
            ) from None
        return self._detail(updated)

    @extend_schema(
        request=JobForceAssignSerializer, responses=ForceAssignResultSerializer
    )
    @action(detail=True, methods=["post"], url_path="force-assign")
    def force_assign(self, request, pk=None):
        """Give an urgent job to a chosen technician now, sending back the jobs they have
        not started that stand in the way (ADR-029). `dry_run` only reports them."""
        job = self.get_object()  # 404 for another organization
        serializer = JobForceAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        technician = (
            Technician.objects.for_organization(request.user.organization)
            .select_related("user")
            .filter(pk=data["technician_id"])
            .first()
        )
        if technician is None:
            raise ValidationError({"technician_id": "Unknown technician."})
        if not technician.user.is_active:
            raise Conflict(
                "That technician is deactivated.", code="technician_inactive"
            )
        try:
            result = scheduling.force_assign(
                job=job,
                technician=technician,
                actor=request.user,
                client_version=data["version"],
                dry_run=data["dry_run"],
            )
        except scheduling.JobNotUrgent:
            raise Conflict(
                "Force-assign is for urgent jobs. Use Assign for this one.",
                code="not_urgent",
            ) from None
        except job_service.IllegalJobTransition:
            raise Conflict(
                f"A {job.status} job cannot be assigned.", code="illegal_transition"
            ) from None
        except job_service.LocationRequired:
            raise Conflict(
                "Set the job's location before assigning it.", code="location_required"
            ) from None
        except OrganizationNotConfigured as error:
            raise Conflict(str(error), code="organization_not_configured") from None
        fresh = self.get_queryset().get(pk=result.job.pk)
        return Response(
            {
                "job": JobDetailSerializer(fresh).data,
                "bumped_job_ids": result.bumped_job_ids,
                "estimated_arrival": result.estimated_arrival,
                "sla_label": result.sla_label,
                "slack_minutes": result.slack_minutes,
                "dry_run": result.dry_run,
            }
        )

    @extend_schema(
        parameters=[OpenApiParameter("days", OpenApiTypes.INT, description="1 to 14")],
        responses=AvailableSlotSerializer(many=True),
    )
    @action(detail=True, methods=["get"], url_path="available-slots")
    def available_slots(self, request, pk=None):
        """When this job could be booked: the earliest start per technician per day (ADR-032)."""
        job = self.get_object()  # 404 for another organization
        try:
            days = int(request.query_params.get("days", 7))
        except ValueError:
            raise ValidationError({"days": "Enter a whole number of days."}) from None
        try:
            slots = scheduling.available_slots(job=job, days=days)
        except job_service.LocationRequired:
            raise Conflict(
                "Set the job's location before looking for times.",
                code="location_required",
            ) from None
        except OrganizationNotConfigured as error:
            raise Conflict(str(error), code="organization_not_configured") from None
        return Response(AvailableSlotSerializer(slots, many=True).data)

    @extend_schema(request=JobUnassignSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"])
    def unassign(self, request, pk=None):
        """Take an assigned job back to the unassigned queue."""
        job = self.get_object()
        serializer = JobUnassignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = job_service.transition(
                job,
                "unassigned",
                request.user,
                client_version=serializer.validated_data["version"],
            )
        except job_service.IllegalJobTransition:
            raise Conflict(
                f"A {job.status} job cannot be unassigned.", code="illegal_transition"
            ) from None
        return self._detail(updated)

    @extend_schema(request=JobPinSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"])
    def location(self, request, pk=None):
        """Place the job on the map by hand (the fix when an address cannot be found)."""
        job = self.get_object()
        serializer = JobPinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            updated = job_service.pin_job(
                job=job,
                lat=data["lat"],
                lng=data["lng"],
                client_version=data["version"],
                actor=request.user,
            )
        except job_service.JobNotEditable:
            raise Conflict(
                "This job is already planned. Unassign it before moving its location.",
                code="job_not_editable",
            ) from None
        return self._detail(updated)

    @extend_schema(request=JobUnassignSerializer, responses=JobDetailSerializer)
    @action(detail=True, methods=["post"], url_path="retry-geocode")
    def retry_geocode(self, request, pk=None):
        """Look the saved address up again."""
        job = self.get_object()
        serializer = JobUnassignSerializer(data=request.data)  # just {version}
        serializer.is_valid(raise_exception=True)
        try:
            updated = job_service.retry_geocode(
                job=job,
                client_version=serializer.validated_data["version"],
                actor=request.user,
            )
        except job_service.JobNotEditable:
            raise Conflict(
                "This job is already planned. Unassign it before changing its location.",
                code="job_not_editable",
            ) from None
        return self._detail(updated)


class GeocodeLookupView(APIView):
    """POST /geocode/lookup/: "where is this address?", without saving anything.
    Lets the job form show the found place (and offer a manual pin) before saving."""

    permission_classes = [IsDispatcher]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "geocode"

    @extend_schema(request=GeocodeLookupSerializer, responses=GeocodeResultSerializer)
    def post(self, request):
        serializer = GeocodeLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(locations.lookup(**serializer.validated_data))


MAP_PIN_LIMIT = 500


class MapJobsView(APIView):
    """GET /map/jobs/: every located job of the organization as a thin pin.

    Jobs without usable coordinates are left out (the list flags those). Capped
    at MAP_PIN_LIMIT, newest plan first; `truncated` says when the cap bit.
    """

    permission_classes = [IsDispatcher]

    @extend_schema(
        parameters=[JobFilterSerializer],
        responses={
            200: inline_serializer(
                "MapJobs",
                {
                    "results": MapJobSerializer(many=True),
                    "truncated": serializers.BooleanField(),
                },
            )
        },
    )
    def get(self, request):
        filters = JobFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        jobs = filters.filter(
            Job.objects.for_organization(request.user.organization).filter(
                lat__isnull=False, lng__isnull=False
            )
        ).order_by("-scheduled_date", "id")
        rows = list(jobs[: MAP_PIN_LIMIT + 1])
        return Response(
            {
                "results": MapJobSerializer(rows[:MAP_PIN_LIMIT], many=True).data,
                "truncated": len(rows) > MAP_PIN_LIMIT,
            }
        )


class ScheduleGenerateView(APIView):
    """POST /schedule/generate/: plan the organization's unassigned jobs for one day.

    Assigns what it can, stores a reason for every decision, and reports jobs that
    could not be planned. Running it again only touches what is still unassigned,
    unless `replan` is true: then jobs the planner placed (not those assigned by hand
    or already started) are planned again first.
    """

    permission_classes = [IsDispatcher]

    @extend_schema(
        request=ScheduleGenerateSerializer, responses=ScheduleResultSerializer
    )
    def post(self, request):
        body = ScheduleGenerateSerializer(
            data=request.data, context={"request": request}
        )
        body.is_valid(raise_exception=True)
        try:
            result = scheduling.generate_schedule(
                organization=request.user.organization,
                actor=request.user,
                plan_date=body.validated_data.get("date"),
                replan=body.validated_data["replan"],
            )
        except OrganizationNotConfigured as error:
            raise Conflict(str(error), code="organization_not_configured") from None
        return Response(ScheduleResultSerializer(result).data)


class ScheduleView(APIView):
    """GET /schedule/?date=: what the planner last decided for a day.

    The same shape `POST /schedule/generate/` returns, read back from the stored
    explanations. It changes nothing, so a reload (or another dispatcher) sees
    the plan without running it again.
    """

    permission_classes = [IsDispatcher]

    @extend_schema(
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, required=False)],
        responses=ScheduleResultSerializer,
    )
    def get(self, request):
        query = ScheduleQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = scheduling.current_schedule(
            organization=request.user.organization,
            plan_date=query.validated_data.get("date"),
        )
        return Response(ScheduleResultSerializer(result).data)


class LiveMapView(APIView):
    """GET /live/?date=: each technician's day as logged: stops done, stops to go, and the
    place of their last action (not GPS)."""

    permission_classes = [IsDispatcher]

    @extend_schema(
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, required=False)],
        responses=LiveDaySerializer,
    )
    def get(self, request):
        query = DashboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        day = live_map.live_day(
            organization=request.user.organization, day=query.validated_data.get("date")
        )
        payload = {
            **day,
            "office": (
                {"lat": day["office"][0], "lng": day["office"][1]}
                if day["office"]
                else None
            ),
        }
        return Response(LiveDaySerializer(payload).data)


class DashboardView(APIView):
    """GET /dashboard/?date=: the day at a glance (counts, who is busy, what needs a look)."""

    permission_classes = [IsDispatcher]

    @extend_schema(
        parameters=[
            OpenApiParameter("date", OpenApiTypes.DATE, required=False),
            OpenApiParameter("week_from", OpenApiTypes.DATE, required=False),
        ],
        responses=DashboardSerializer,
    )
    def get(self, request):
        query = DashboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        summary = dashboard.day_summary(
            organization=request.user.organization,
            day=query.validated_data.get("date"),
            week_from=query.validated_data.get("week_from"),
        )
        return Response(
            DashboardSerializer(
                {
                    "date": summary.day,
                    "total": summary.total,
                    "counts": summary.counts,
                    "urgent_waiting": summary.urgent_waiting,
                    "technicians": summary.technicians,
                    "attention": summary.attention,
                    "week": summary.week,
                }
            ).data
        )


class ScheduleMetricsView(APIView):
    """GET /schedule/metrics/?date=: the day's plan next to a round-robin baseline.

    Reads only. Same jobs, same technicians, timed the same way (ADR-030).
    """

    permission_classes = [IsDispatcher]

    @extend_schema(
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, required=False)],
        responses=DayMetricsSerializer,
    )
    def get(self, request):
        query = ScheduleQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        try:
            result = scheduling.day_metrics(
                organization=request.user.organization,
                plan_date=query.validated_data.get("date"),
            )
        except OrganizationNotConfigured as error:
            raise Conflict(str(error), code="organization_not_configured") from None
        data = {
            "plan_date": result.plan_date,
            "jobs": result.jobs,
            "in_queue": result.in_queue,
            "plan": result.plan,
            "baseline": result.baseline,
        }
        return Response(DayMetricsSerializer(data).data)


# ---- the technician's own day (S2-7) ------------------------------------------
def _my_technician(request):
    """The signed-in technician's profile, or 404 (a technician user with no profile
    has nothing to show)."""
    technician = (
        Technician.objects.for_organization(request.user.organization)
        .filter(user=request.user)
        .first()
    )
    if technician is None:
        raise NotFound("No technician profile.")
    return technician


class TechnicianJobsView(generics.ListAPIView):
    """GET /technician/me/jobs/?date=: the signed-in technician's own jobs for a day,
    in the order they will be visited. Nobody else's job can appear here."""

    permission_classes = [IsTechnician]
    serializer_class = TechnicianJobSerializer
    pagination_class = (
        None  # one technician's day is small and bounded by the daily limit
    )

    @extend_schema(
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, required=False)],
        responses=TechnicianJobSerializer(many=True),
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        query = TechnicianJobsQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        organization = self.request.user.organization
        day = query.validated_data.get("date") or job_service.local_date(
            None, organization.timezone
        )
        return (
            Job.objects.for_organization(organization)
            .filter(technician=_my_technician(self.request))
            .filter(
                Q(scheduled_date=day, status__in=["assigned", "ongoing", "completed"])
                # A job still open from an earlier day must stay visible: it blocks
                # starting anything else until it is finished or marked incomplete.
                | Q(status="ongoing")
            )
            .order_by(F("sequence_position").asc(nulls_last=True), "slot_start", "id")
        )


class _TechnicianJobAction(APIView):
    """POST /technician/me/jobs/{id}/<action>/. Repeating it answers 200 (the job as
    it is now), a job in the wrong state 409, and a job that is not theirs 404."""

    permission_classes = [IsTechnician]

    def perform(self, request, job, technician):
        raise NotImplementedError

    def post(self, request, pk):
        technician = _my_technician(request)
        job = (
            Job.objects.for_organization(request.user.organization)
            .filter(pk=pk)
            .first()
        )
        if job is None:
            raise NotFound()
        try:
            done = self.perform(request, job, technician)
        except job_service.NotYourJob:
            raise NotFound() from None  # same answer for "not yours" and "does not exist"
        except job_service.AnotherJobOngoing as error:
            raise Conflict(str(error), code="another_job_ongoing") from None
        except job_service.IllegalJobTransition:
            current = Job.objects.get(pk=job.pk).status
            raise Conflict(
                f"A {current} job cannot be changed that way.",
                code="illegal_transition",
            ) from None
        except job_service.FollowUpInvalid as error:
            raise ValidationError({"follow_up_date": [str(error)]}) from None
        return Response(TechnicianJobSerializer(done).data)


class TechnicianArriveView(_TechnicianJobAction):
    @extend_schema(request=None, responses=TechnicianJobSerializer)
    def post(self, request, pk):
        return super().post(request, pk)

    def perform(self, request, job, technician):
        return job_service.arrive_job(
            job=job, technician=technician, actor=request.user
        )


def _reestimate(technician, job):
    """Restate the technician's later stops. A failure here never undoes their action."""
    try:
        scheduling.reestimate_after_finish(technician=technician, finished_job=job)
    except Exception:
        logging.getLogger(__name__).exception(
            "re-estimate failed for %s", technician.pk
        )


class TechnicianCompleteView(_TechnicianJobAction):
    @extend_schema(request=None, responses=TechnicianJobSerializer)
    def post(self, request, pk):
        return super().post(request, pk)

    def perform(self, request, job, technician):
        done = job_service.complete_job(
            job=job, technician=technician, actor=request.user
        )
        _reestimate(technician, done)
        return done


class TechnicianNotViableView(_TechnicianJobAction):
    """The job cannot be done at all (not just "ran out of time"). Same outcome, Incomplete,
    with the reason marked "Not viable" so the dispatcher can tell and cancel it."""

    @extend_schema(
        request=TechnicianNotViableSerializer, responses=TechnicianJobSerializer
    )
    def post(self, request, pk):
        return super().post(request, pk)

    def perform(self, request, job, technician):
        serializer = TechnicianNotViableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        marked = job_service.incomplete_job(
            job=job,
            technician=technician,
            actor=request.user,
            reason=serializer.validated_data["reason"],
            not_viable=True,
        )
        _reestimate(technician, marked)
        return marked


class TechnicianIncompleteView(_TechnicianJobAction):
    @extend_schema(
        request=TechnicianIncompleteSerializer, responses=TechnicianJobSerializer
    )
    def post(self, request, pk):
        return super().post(request, pk)

    def perform(self, request, job, technician):
        serializer = TechnicianIncompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        returned = job_service.incomplete_job(
            job=job,
            technician=technician,
            actor=request.user,
            reason=serializer.validated_data["reason"],
            follow_up_date=serializer.validated_data["follow_up_date"],
        )
        _reestimate(technician, returned)
        return returned
