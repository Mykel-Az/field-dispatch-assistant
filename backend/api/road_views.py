"""POST /routes/road/: the roads between a technician's stops, for drawing on the map (ADR-048).

Only coordinates go to the routing server: no names, no addresses, no job ids (ADR-019).
Optional, like the road distances: with no ROAD_PROVIDER_URL, or on any trouble, the
answer is "no line" and the map keeps its straight dashed line.
"""

import hashlib
import json
import logging

from django.conf import settings
from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from roads.osrm import MAX_ROUTE_POINTS, route_geometry

from .permissions import IsDispatcher

log = logging.getLogger("roads")

_KEEP_SECONDS = 7 * 24 * 3600  # a street map changes slowly
_COOLDOWN_SECONDS = 60  # after a failure, leave the routing server alone for a minute
_DOWN_KEY = "roads-geometry-down"


class RoadRouteInputSerializer(serializers.Serializer):
    points = serializers.ListField(
        child=serializers.ListField(
            child=serializers.FloatField(), min_length=2, max_length=2
        ),
        min_length=2,
        max_length=MAX_ROUTE_POINTS,
    )

    def validate_points(self, value):
        for lat, lng in value:
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise serializers.ValidationError("A point is outside the world.")
        return value


class RoadRouteSerializer(serializers.Serializer):
    # [[lat, lng], ...] following the roads; null when the straight line should be kept
    line = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()), allow_null=True
    )


class RoadRouteView(APIView):
    permission_classes = [IsDispatcher]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "routes"

    @extend_schema(request=RoadRouteInputSerializer, responses=RoadRouteSerializer)
    def post(self, request):
        body = RoadRouteInputSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        points = [(lat, lng) for lat, lng in body.validated_data["points"]]
        url = getattr(settings, "ROAD_PROVIDER_URL", "")
        if not url or cache.get(_DOWN_KEY):
            return Response({"line": None})
        key = (
            "road-line:"
            + hashlib.sha256(
                json.dumps([(round(a, 5), round(b, 5)) for a, b in points]).encode()
            ).hexdigest()
        )
        line = cache.get(key)
        if line is None:
            try:
                line = [list(p) for p in route_geometry(url, points)]
            except Exception as error:  # noqa: BLE001 - any failure: keep the straight line
                cache.set(_DOWN_KEY, 1, _COOLDOWN_SECONDS)
                log.warning("road geometry unavailable: %s", error)
                return Response({"line": None})
            cache.set(key, line, _KEEP_SECONDS)
        return Response({"line": line})
