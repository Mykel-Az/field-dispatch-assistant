"""AI assist endpoints (suggestion only). Register in api/urls.py."""

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, Throttled
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Job
from .permissions import IsDispatcher
from .services import ai_assist
from .services import jobs as job_service


class AIFailed(APIException):
    status_code = 503
    default_code = "ai_unavailable"
    default_detail = "AI assist is not available right now. Fill the form by hand."


class AIRejected(APIException):
    status_code = 422
    default_code = "ai_rejected"
    default_detail = "The AI answer was not usable. Fill the form by hand."


class AIStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()  # the server has AI switched on at all
    intake = (
        serializers.BooleanField()
    )  # ...and this organization allows job suggestions
    explain = serializers.BooleanField()  # ...and explanations


class AIStatusView(APIView):
    """GET /ai/status/: lets the pages hide their AI buttons when the feature is off."""

    permission_classes = [IsDispatcher]

    @extend_schema(responses=AIStatusSerializer)
    def get(self, request):
        org, on = request.user.organization, bool(settings.AI_ENABLED)
        return Response(
            {
                "enabled": on,
                "intake": on and org.ai_intake_enabled,
                "explain": on and org.ai_explain_enabled,
            }
        )


class JobSuggestInputSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=2000, trim_whitespace=True)


class JobSuggestionSerializer(serializers.Serializer):
    category = serializers.CharField()  # checked by ai_assist.parse_suggestion
    title = serializers.CharField(required=False, max_length=100)
    is_urgent = serializers.BooleanField(required=False)
    priority = serializers.CharField(required=False)
    estimated_duration_minutes = serializers.IntegerField(
        required=False, min_value=1, max_value=1440
    )


class JobSuggestView(APIView):
    """POST /jobs/suggest/: suggested form fields for a description. Saves nothing."""

    permission_classes = [IsDispatcher]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(request=JobSuggestInputSerializer, responses=JobSuggestionSerializer)
    def post(self, request):
        body = JobSuggestInputSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if not (settings.AI_ENABLED and request.user.organization.ai_intake_enabled):
            raise AIFailed("AI assist is switched off.")
        try:
            suggestion = ai_assist.suggest_job(
                organization=request.user.organization,
                description=body.validated_data["description"],
            )
        except ai_assist.AIQuotaExceeded:
            raise Throttled(
                detail="This month's AI allowance is used up. Fill the form by hand."
            ) from None
        except ai_assist.AISuggestionRejected:
            raise AIRejected() from None
        except ai_assist.AIUnavailable as error:
            # Only dispatchers reach this. The reason ("provider answered 404: model
            # not found") is what the person fixing the setup needs.
            reason = str(error)
            raise AIFailed(
                f"AI assist is not available right now ({reason}). Fill the form by hand."
                if reason
                else None
            ) from None
        return Response(suggestion)


class ExplainInputSerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    job_id = serializers.IntegerField(required=False, min_value=1)
    technician_id = serializers.IntegerField(required=False, min_value=1)

    def validate(self, attrs):
        if ("job_id" in attrs) != ("technician_id" in attrs):
            raise serializers.ValidationError(
                "Give job_id and technician_id together, or neither."
            )
        return attrs


class ExplainResultSerializer(serializers.Serializer):
    text = serializers.CharField()
    source = serializers.CharField()


class ScheduleExplainView(APIView):
    """POST /schedule/explain/: the day's summary, or "why not technician X for job Y?".

    Always answers 200 with usable text: `source` says whether the AI or the template
    wrote it. Changes nothing."""

    permission_classes = [IsDispatcher]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(request=ExplainInputSerializer, responses=ExplainResultSerializer)
    def post(self, request):
        body = ExplainInputSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        organization = request.user.organization
        data = body.validated_data
        job_id = data.get("job_id")
        if (
            job_id is not None
            and not Job.objects.for_organization(organization)
            .filter(pk=job_id)
            .exists()
        ):
            raise NotFound()  # same answer for another organization's job
        try:
            return Response(
                ai_assist.explain_plan(
                    organization=organization,
                    plan_date=data.get("date")
                    or job_service.local_date(None, organization.timezone),
                    job_id=job_id,
                    technician_id=data.get("technician_id"),
                )
            )
        except ai_assist.NotInPlan:
            raise NotFound("That job is not part of this day's plan.") from None
