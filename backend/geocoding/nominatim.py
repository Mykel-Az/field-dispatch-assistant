"""Geocoding through OpenStreetMap's Nominatim. Standard library only.

Public instance rules (https://operations.osmfoundation.org/policies/nominatim/):
at most 1 request per second, an identifying User-Agent, and cache results. The
`NominatimGeocoder` class only talks and parses; `CachedNominatimGeocoder` adds
the cache and the throttle and is what settings.GEOCODER_CLASS points at.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .base import APPROXIMATE, OK, GeocodeResult, GeocodingError
from .cache import CachingGeocoder, GeocodeCache
from .throttle import Throttle

DEFAULT_URL = "https://nominatim.openstreetmap.org/search"

# Result types that mean "a specific building or door", as opposed to a street or area.
_PRECISE_TYPES = {"house", "building", "apartments", "yes"}


def parse_response(payload, postal_code: str = "") -> GeocodeResult | None:
    """Turn Nominatim's JSON (a list of places, best first) into a result.

    Pure function, so it is tested against saved responses with no network.
    Returns None when nothing matched. Raises GeocodingError on a shape it
    does not understand (so a changed API is a visible failure, not a wrong pin).
    """
    if not isinstance(payload, list):
        raise GeocodingError("unexpected response shape")
    if not payload:
        return None
    best = payload[0]
    try:
        lat, lng = float(best["lat"]), float(best["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise GeocodingError("response has no usable coordinates") from exc
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise GeocodingError("coordinates out of range")

    address = best.get("address") or {}
    precise = (
        bool(address.get("house_number")) or best.get("addresstype") in _PRECISE_TYPES
    )
    label = str(best.get("display_name", ""))[:255]
    return GeocodeResult(
        round(lat, 6), round(lng, 6), OK if precise else APPROXIMATE, label
    )


# A suite or unit is not part of the street address, and Nominatim's free-text search
# fails on it ("1400 Lavaca St, Ste 100, Austin" finds nothing; without "Ste 100" it
# finds the building). `UNIT` matches "Ste 100", "Suite C-120", "Apt 4B", "# 290".
_UNIT_WORDS = r"(?:ste|suite|unit|apt|apartment|bldg|building|fl|floor|rm|room)"
_UNIT_SEGMENT = re.compile(rf"^\s*(?:{_UNIT_WORDS}\b\.?|#).*$", re.IGNORECASE)
_UNIT_INLINE = re.compile(
    rf"\s+(?:{_UNIT_WORDS}\b\.?\s*#?\s*(?:[\w-]*\d[\w-]*|[A-Za-z]\b)|#\s*[\w-]+)",
    re.IGNORECASE,
)
_TRAILING_ZIP = re.compile(r"[\s,]*\b(\d{5}(?:-\d{4})?)\s*$")


def search_text(address: str, postal_code: str) -> str:
    """What to ask Nominatim: the street address without suite or unit numbers, and
    the ZIP once. A ZIP typed at the end of the address is the same ZIP as the ZIP
    field, and sending it twice ("..., TX 78702, 78702") makes the search fail."""
    street = address.strip()
    zip_code = postal_code.strip()
    found = _TRAILING_ZIP.search(street)
    if found:
        street = street[: found.start()]
        zip_code = zip_code or found.group(1)
    segments = [seg for seg in street.split(",") if not _UNIT_SEGMENT.match(seg)]
    street = _UNIT_INLINE.sub("", ", ".join(seg.strip() for seg in segments))
    return ", ".join(part for part in (street.strip(" ,"), zip_code) if part)


def search_attempts(address: str, postal_code: str) -> list[str]:
    """What to ask, in order, until something matches. Free text is picky: a wrong
    ZIP, a missing "St", or a neighbourhood name in the middle each make the full
    line return nothing, while a looser question still finds the street.

    1. street, city, state and ZIP as typed (without unit numbers)
    2. the same without the ZIP (a wrong ZIP is the commonest reason for no match)
    3. the first line only ("123 Main St") with the ZIP
    4. the ZIP alone: only the area is known, so the result is "approximate"
    """
    full = search_text(address, postal_code)
    street = _TRAILING_ZIP.sub("", address.strip())
    zip_code = postal_code.strip() or (
        found.group(1) if (found := _TRAILING_ZIP.search(address.strip())) else ""
    )
    # Without a city or state, a street name alone could match any town in the
    # country, so the ZIP-less question is only asked when the address says where.
    no_zip = search_text(street, "") if "," in street else ""
    first_line = search_text(street.split(",")[0], zip_code)
    attempts: list[str] = []
    for text in (full, no_zip, first_line, zip_code):
        if text and text not in attempts:
            attempts.append(text)
    return attempts


class NominatimGeocoder:
    def __init__(
        self,
        base_url=None,
        user_agent=None,
        timeout=8.0,
        country_codes="us",
        fetch=None,
        pause=None,
    ):
        self.base_url = base_url or os.environ.get("NOMINATIM_URL", DEFAULT_URL)
        self.user_agent = user_agent or os.environ.get(
            "NOMINATIM_USER_AGENT",
            "field-dispatch-assistant (set NOMINATIM_USER_AGENT)",
        )
        self.timeout = timeout
        self.country_codes = country_codes
        self._fetch = fetch or self._http_get
        # Called before every request after the first: the public service allows one
        # a second, and a fallback is one more request.
        self._pause = pause

    def build_url(self, address: str, postal_code: str, text: str | None = None) -> str:
        params = {
            "q": search_text(address, postal_code) if text is None else text,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
        }
        if self.country_codes:
            params["countrycodes"] = self.country_codes
        return f"{self.base_url}?{urllib.parse.urlencode(params)}"

    def geocode(self, address: str, postal_code: str) -> GeocodeResult | None:
        if not (address.strip() or postal_code.strip()):
            return None
        for number, text in enumerate(search_attempts(address, postal_code)):
            if number and self._pause:
                self._pause()
            body = self._fetch(self.build_url(address, postal_code, text))
            try:
                payload = json.loads(body)
            except (TypeError, ValueError) as exc:
                raise GeocodingError("response is not JSON") from exc
            result = parse_response(payload, postal_code)
            if result is not None:
                return result
        return None

    def _http_get(self, url: str) -> str:
        request = urllib.request.Request(
            url, headers={"User-Agent": self.user_agent, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise GeocodingError(f"provider answered {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise GeocodingError(f"provider unreachable: {exc}") from exc


class CachedNominatimGeocoder(CachingGeocoder):
    """What the app uses: Nominatim behind a cache and a 1 request/second throttle.

    SHARED = True tells api.services.locations to keep one instance per process,
    otherwise the cache and the throttle would reset on every lookup.
    """

    SHARED = True

    def __init__(self):
        throttle = Throttle(1.0)
        super().__init__(
            NominatimGeocoder(pause=throttle.wait), GeocodeCache(), throttle
        )
