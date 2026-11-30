# ADR-044: Geocoding falls back to looser questions; the Jobs list pages by 20 and searches titles

Status: accepted (Sprint 3)

## Context
Manual testing: about 2 of 10 typed addresses resolved on the organization form and the job form. Nominatim's free-text search returns nothing when anything in the line is off: a wrong ZIP, a neighbourhood name, a missing "St". One strict question per address meant a miss was final.

## Decision
`NominatimGeocoder.geocode` asks up to four questions and stops at the first match:
1. street, city, state, ZIP as typed (unit numbers removed, as before);
2. the same without the ZIP, only when the address names a place (a bare "12 Elm St" would match any town in the country, which is worse than no match);
3. the first line with the ZIP;
4. the ZIP alone, which is reported as `approximate` (the dispatcher can still drop a pin).
Requests after the first wait on the shared 1 request/second throttle. A provider error (timeout, 5xx) ends the chain at once and is never cached. Hits and misses are cached under the original address, so a repeat costs nothing.

The pin dialog stays the way out for anything still not found. Real-network accuracy cannot be measured from the sandbox; all tests inject the fetch function.

## Also in this change (no new features, requested tweaks)
- Jobs list: 20 per page (`JobPagination`; the global default stays 50) and a title search (`search`, case-insensitive contains, debounced 300 ms in the filter bar, kept in the URL, also applied by the Map filters).
- Header: a day/night icon toggle beside the notification bell (also for technicians); the menu button is hidden from the `lg` breakpoint, where the sidebar is always shown.
- Dark palette softened (no pure black/white, dimmed status colours, dimmed map tiles).

## Not changed: map lines
The road provider (ADR-040) supplies distances and times only. The map still draws straight lines between stops. Drawing road geometry is a separate feature and was left out under the "no new features" rule.
