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
