from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsDispatcher
from .services import notifications


class NotificationItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    kind = serializers.CharField()
    technician = serializers.CharField()
    reason = serializers.CharField(allow_blank=True)
    at = serializers.DateTimeField()
    unread = serializers.BooleanField()


class NotificationGroupSerializer(serializers.Serializer):
    job_id = serializers.IntegerField()
    job_title = serializers.CharField()
    items = NotificationItemSerializer(many=True)


class NotificationsSerializer(serializers.Serializer):
    unread = serializers.IntegerField()
    groups = NotificationGroupSerializer(many=True)


class NotificationsView(APIView):
    """GET /notifications/: what technicians did in the field, grouped by job."""

    permission_classes = [IsDispatcher]

    @extend_schema(responses=NotificationsSerializer)
    def get(self, request):
        return Response(notifications.for_dispatcher(request.user))


class NotificationsReadView(APIView):
    """POST /notifications/read/: the bell's red dot goes away (the list stays)."""

    permission_classes = [IsDispatcher]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        notifications.mark_all_read(request.user)
        return Response(status=204)
