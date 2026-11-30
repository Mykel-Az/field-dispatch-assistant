"""Road distance from an OSRM-compatible routing server (ADR-040).

Implements the engine's DistanceProvider. Anything that goes wrong (server down, slow,
odd answer, call budget used) falls back to straight-line distance for that pair, and
after a failure the network is left alone for a while, so a dead server costs the
planner one short timeout, not hundreds.
"""

import json
import logging
import time
import urllib.request
from collections.abc import Callable

from dispatch_engine.distance import HaversineProvider
from dispatch_engine.types import Location

log = logging.getLogger("roads")

METERS_PER_MILE = 1609.344
Fetch = Callable[[str, float], bytes]


def _http_get(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "field-dispatch-assistant"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class RoadDistanceProvider:
    def __init__(
        self,
        base_url: str,
        speed_mph: float,
        *,
        timeout: float = 2.0,
        max_calls: int = 400,
        cooldown_seconds: float = 60.0,
        fetch: Fetch | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_calls = max_calls
        self.cooldown_seconds = cooldown_seconds
        self._fetch = fetch or _http_get
        self._clock = clock
        self._fallback = HaversineProvider(speed_mph)
        self._speed_mph = speed_mph
        self._cache: dict[tuple, float] = {}
        self._calls = 0
        self._down_until = 0.0
        self.fallbacks = 0  # pairs answered by straight line instead

    @staticmethod
    def _key(a: Location, b: Location) -> tuple:
        return (round(a.lat, 5), round(a.lng, 5), round(b.lat, 5), round(b.lng, 5))

    def _road_miles(self, a: Location, b: Location) -> float | None:
        key = self._key(a, b)
        if key in self._cache:
            return self._cache[key]
        if self._calls >= self.max_calls or self._clock() < self._down_until:
            return None
        self._calls += 1
        url = (
            f"{self.base_url}/route/v1/driving/{a.lng},{a.lat};{b.lng},{b.lat}"
            "?overview=false"
        )
        try:
            data = json.loads(self._fetch(url, self.timeout))
            meters = float(data["routes"][0]["distance"])
            if data.get("code") != "Ok" or meters < 0:
                raise ValueError("no route")
        except Exception as error:  # noqa: BLE001 - any failure means: use the straight line
            self._down_until = self._clock() + self.cooldown_seconds
            log.warning("road distance unavailable, using straight line: %s", error)
            return None
        self._cache[key] = meters / METERS_PER_MILE
        return self._cache[key]

    def miles(self, a: Location, b: Location) -> float:
        if a == b:
            return 0.0
        road = self._road_miles(a, b)
        if road is None:
            self.fallbacks += 1
            return self._fallback.miles(a, b)
        return road

    def travel_minutes(self, a: Location, b: Location) -> float:
        if a == b:
            return 0.0
        road = self._road_miles(a, b)
        if road is None:
            self.fallbacks += 1
            return self._fallback.travel_minutes(a, b)
        return road / self._speed_mph * 60  # already on roads: no ROAD_FACTOR


# ---- the drawn route (ADR-048) -----------------------------------------------------
MAX_ROUTE_POINTS = 25


def route_geometry(
    base_url: str,
    points: list[tuple[float, float]],
    *,
    timeout: float = 4.0,
    fetch: Fetch | None = None,
) -> list[tuple[float, float]]:
    """The roads from point to point, as (lat, lng) pairs to draw.

    One request for the whole run, in the order given. Raises on any trouble (server
    down, no route, odd answer): the caller keeps the straight line.
    """
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("base_url must start with http:// or https://")
    if not 2 <= len(points) <= MAX_ROUTE_POINTS:
        raise ValueError(f"a route needs 2 to {MAX_ROUTE_POINTS} points")
    coords = ";".join(f"{lng},{lat}" for lat, lng in points)
    url = (
        f"{base_url.rstrip('/')}/route/v1/driving/{coords}"
        "?overview=simplified&geometries=geojson"
    )
    data = json.loads((fetch or _http_get)(url, timeout))
    if data.get("code") != "Ok":
        raise ValueError("no route")
    line = data["routes"][0]["geometry"]["coordinates"]
    out = [(float(lat), float(lng)) for lng, lat in line]
    if len(out) < 2:
        raise ValueError("empty route")
    return out
