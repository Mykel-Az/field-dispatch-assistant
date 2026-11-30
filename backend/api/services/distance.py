"""Which DistanceProvider the planner uses (ADR-040).

Off by default: straight-line distance. Set ROAD_PROVIDER_URL to an OSRM-compatible
server to use real road distances; any trouble falls back to straight line.
To remove the feature: delete this file and the roads/ package, and put
HaversineProvider back at the call sites.
"""

from django.conf import settings

from dispatch_engine.distance import DistanceProvider, HaversineProvider


def get_distance_provider(speed_mph: float) -> DistanceProvider:
    url = getattr(settings, "ROAD_PROVIDER_URL", "")
    if not url:
        return HaversineProvider(speed_mph=speed_mph)
    from roads.osrm import RoadDistanceProvider

    return RoadDistanceProvider(url, speed_mph)
