# ADR-033: Dark mode by redefining the design tokens

## Context
Dispatchers work long hours, some at night, and many phones are set to dark. The
interface already reads every colour from CSS variables (`index.css`), never raw colours
in components, so a second theme should not touch components.

## Decision
- `index.css` has a dark set of the same variables. It applies when the person has
  chosen dark (`data-theme="dark"`), or when they have not chosen and the system prefers
  dark (`prefers-color-scheme`). A choice of light beats a dark system.
- A day/night switch is available to dispatchers and technicians. The choice is kept in `localStorage` on that device (best effort:
  if storage is blocked the choice still holds for the visit).
- A four-line script in `index.html` applies a saved choice before the first paint, so
  there is no flash of the wrong theme.
- Contrast was checked by script: every text and background pair is at least 4.5:1,
  input borders and the brand colour on surfaces at least 3:1. Status is still never
  colour alone: each status has its own glyph (`shared/status.ts`).

## Alternatives
- **Follow the system only, no switch.** Rejected: a dispatcher in a bright office
  with a dark phone cannot override it.
- **A server-side preference.** Rejected: more API for a per-device taste.

## Trade-offs
- Map tiles are third-party images. They were first left light; they are now dimmed
  in dark mode ([ADR-044](044-geocoding-fallbacks-and-jobs-list.md)). True dark tiles
  would be the fuller solution.
- The sign-in page has no switch; it follows the system.
- The two dark blocks in `index.css` (explicit and system) must stay identical. CSS has
  no way to share them without a build step.
