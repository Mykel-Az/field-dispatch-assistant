# ADR-042: Settings live with the account; the office location is found or placed, never typed

Date: 2026-11-29 · Status: Accepted

## Context
"Organization" sat among the daily-work pages, and its form asked for latitude and
longitude. Dispatchers should not handle coordinates, and a setup page is not a place
people go every day.

## Decision
1. **Settings** is a link in the account area (bottom of the sidebar, bottom of the phone
   drawer) next to theme and sign out, for staff only. The route is unchanged
   (`/organization`); the page title is "Settings". The main list is the daily work:
   Dashboard, Jobs, Plan, Map, Technicians, Team.
2. **No latitude/longitude fields.** The dispatcher types an address. "Find this address"
   (and Save, when the address changed) looks it up through the same lookup the job form
   uses. If it is not found, Save is refused with a plain message and "Place it on the map"
   opens a dialog with the same map as the job page: click or drag the pin, "Use this spot".
   Saving with coordinates still marks the location "manual", as before; the API is unchanged.
3. A changed address is never saved with the old coordinates.

## Trade-offs
- A head dispatcher whose address is only approximately found cannot nudge it unless they
  open the map: "Set on the map" is always shown beside the address for that.
- Tile maps need internet; without it the dialog shows no tiles (same as the job map).
