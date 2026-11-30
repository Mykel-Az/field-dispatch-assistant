"""Real-road distances: optional, cached, and always falling back to straight line (ADR-040)."""

import json

import pytest

from api.services.distance import get_distance_provider
from dispatch_engine.distance import HaversineProvider
from dispatch_engine.types import Location
from roads.osrm import METERS_PER_MILE, RoadDistanceProvider

A = Location(30.2672, -97.7431)
B = Location(30.3072, -97.7531)


def answer(meters):
    return json.dumps(
        {"code": "Ok", "routes": [{"distance": meters, "duration": 1}]}
    ).encode()


class Server:
    def __init__(self, reply=None, fail=False):
        self.reply, self.fail, self.urls = reply or answer(8046.72), fail, []

    def __call__(self, url, timeout):
        self.urls.append(url)
        if self.fail:
            raise OSError("down")
        return self.reply


def provider(server, **kw):
    return RoadDistanceProvider("https://r.example/", 30.0, fetch=server, **kw)


def test_off_by_default_is_straight_line(settings):
    settings.ROAD_PROVIDER_URL = ""
    assert isinstance(get_distance_provider(30.0), HaversineProvider)


def test_url_turns_roads_on(settings):
    settings.ROAD_PROVIDER_URL = "https://r.example"
    assert isinstance(get_distance_provider(30.0), RoadDistanceProvider)


def test_road_miles_and_minutes():
    p = provider(Server())
    assert p.miles(A, B) == pytest.approx(8046.72 / METERS_PER_MILE)
    assert p.travel_minutes(A, B) == pytest.approx(5.0 / 30.0 * 60)


def test_url_has_lng_before_lat():
    s = Server()
    provider(s).miles(A, B)
    assert f"{A.lng},{A.lat};{B.lng},{B.lat}" in s.urls[0]


def test_same_pair_is_asked_once():
    s = Server()
    p = provider(s)
    p.miles(A, B), p.travel_minutes(A, B), p.miles(A, B)
    assert len(s.urls) == 1


def test_same_place_costs_nothing_and_no_call():
    s = Server()
    assert provider(s).miles(A, A) == 0.0 and s.urls == []


def test_server_down_falls_back_and_stops_asking():
    s = Server(fail=True)
    p = provider(s)
    straight = HaversineProvider(30.0)
    assert p.miles(A, B) == straight.miles(A, B)
    assert p.travel_minutes(B, A) == straight.travel_minutes(B, A)
    assert len(s.urls) == 1 and p.fallbacks == 2


def test_it_asks_again_after_the_cooldown():
    now = [0.0]
    s = Server(fail=True)
    p = provider(s, clock=lambda: now[0], cooldown_seconds=10)
    p.miles(A, B)
    now[0] = 11
    p.miles(B, A)
    assert len(s.urls) == 2


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"{}",
        json.dumps({"code": "NoRoute", "routes": [{"distance": 1}]}).encode(),
        answer(-5),
    ],
)
def test_odd_answers_fall_back(raw):
    p = provider(Server(reply=raw))
    assert p.miles(A, B) == HaversineProvider(30.0).miles(A, B)


def test_call_budget_then_straight_line():
    s = Server()
    p = provider(s, max_calls=1)
    p.miles(A, B)
    p.miles(B, A)
    assert len(s.urls) == 1 and p.fallbacks == 1


def test_bad_url_is_refused():
    with pytest.raises(ValueError):
        RoadDistanceProvider("file:///etc/passwd", 30.0)


def test_nearby_but_different_places_are_not_mixed_up():
    s = Server()
    p = provider(s)
    p.miles(A, B)
    p.miles(Location(A.lat + 0.01, A.lng), B)
    assert len(s.urls) == 2


# ---- the drawn route (ADR-048) ----------------------------------------------------
def geometry(*coords):
    return json.dumps(
        {
            "code": "Ok",
            "routes": [
                {"geometry": {"type": "LineString", "coordinates": list(coords)}}
            ],
        }
    ).encode()


def test_route_geometry_asks_once_in_order_and_swaps_lng_lat():
    from roads.osrm import route_geometry

    server = Server(reply=geometry([-97.74, 30.26], [-97.75, 30.27], [-97.76, 30.3]))
    line = route_geometry(
        "https://r.example/", [(30.26, -97.74), (30.3, -97.76)], fetch=server
    )
    assert line == [(30.26, -97.74), (30.27, -97.75), (30.3, -97.76)]
    assert len(server.urls) == 1
    assert "/route/v1/driving/-97.74,30.26;-97.76,30.3?" in server.urls[0]
    assert "geometries=geojson" in server.urls[0]


@pytest.mark.parametrize(
    "reply",
    [
        b"not json",
        b'{"code": "NoRoute"}',
        b'{"code": "Ok", "routes": []}',
        geometry([-97.7, 30.2]),
    ],
)
def test_route_geometry_raises_on_any_odd_answer(reply):
    from roads.osrm import route_geometry

    with pytest.raises(Exception):  # noqa: B017 - which one does not matter, the caller falls back
        route_geometry("https://r.example", [(1, 2), (3, 4)], fetch=Server(reply=reply))


def test_route_geometry_refuses_too_few_or_too_many_points_and_bad_urls():
    from roads.osrm import MAX_ROUTE_POINTS, route_geometry

    with pytest.raises(ValueError):
        route_geometry("https://r.example", [(1, 2)], fetch=Server())
    with pytest.raises(ValueError):
        route_geometry(
            "https://r.example", [(1, 2)] * (MAX_ROUTE_POINTS + 1), fetch=Server()
        )
    with pytest.raises(ValueError):
        route_geometry("ftp://r.example", [(1, 2), (3, 4)], fetch=Server())


class TestRoadRouteEndpoint:
    URL = "/api/routes/road/"
    POINTS = [[30.26, -97.74], [30.3, -97.76], [30.31, -97.7]]

    @pytest.fixture(autouse=True)
    def _fresh_cache(self):
        from django.core.cache import cache

        cache.clear()
        yield
        cache.clear()

    def post(self, user, points=None, **extra):
        from api.tests.conftest import client_for

        return client_for(user).post(
            self.URL, {"points": points or self.POINTS}, format="json"
        )

    def test_without_a_road_server_the_answer_is_no_line(self, dispatcher_a, settings):
        settings.ROAD_PROVIDER_URL = ""
        response = self.post(dispatcher_a)
        assert response.status_code == 200
        assert response.json() == {"line": None}

    def test_with_a_road_server_the_line_comes_back_and_is_cached(
        self, dispatcher_a, settings, monkeypatch
    ):
        settings.ROAD_PROVIDER_URL = "https://r.example"
        calls = []

        def fake(base, points, **kw):
            calls.append(points)
            return [(30.26, -97.74), (30.28, -97.75), (30.3, -97.76)]

        monkeypatch.setattr("api.road_views.route_geometry", fake)
        first = self.post(dispatcher_a).json()
        again = self.post(dispatcher_a).json()
        assert (
            first
            == again
            == {"line": [[30.26, -97.74], [30.28, -97.75], [30.3, -97.76]]}
        )
        assert len(calls) == 1

    def test_a_failing_server_gives_no_line_and_is_left_alone_for_a_while(
        self, dispatcher_a, settings, monkeypatch
    ):
        settings.ROAD_PROVIDER_URL = "https://r.example"
        calls = []

        def boom(*a, **k):
            calls.append(1)
            raise OSError("down")

        monkeypatch.setattr("api.road_views.route_geometry", boom)
        assert self.post(dispatcher_a).json() == {"line": None}
        other = [[30.0, -97.0], [30.1, -97.1]]
        assert self.post(dispatcher_a, other).json() == {"line": None}
        assert len(calls) == 1  # the second request did not try the server

    def test_bad_points_are_a_400(self, dispatcher_a, settings):
        settings.ROAD_PROVIDER_URL = "https://r.example"
        assert self.post(dispatcher_a, [[1, 2]]).status_code == 400
        assert self.post(dispatcher_a, [[91, 0], [0, 0]]).status_code == 400
        assert self.post(dispatcher_a, [[1, 2, 3], [4, 5, 6]]).status_code == 400
        assert self.post(dispatcher_a, [[0, 0]] * 26).status_code == 400

    def test_a_technician_may_not_ask(self, technician_a):
        assert self.post(technician_a).status_code == 403

    def test_anonymous_is_refused(self):
        from rest_framework.test import APIClient

        assert APIClient().post(
            self.URL, {"points": self.POINTS}, format="json"
        ).status_code in (401, 403)
