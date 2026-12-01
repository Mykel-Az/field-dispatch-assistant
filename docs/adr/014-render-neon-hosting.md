# ADR-014: Render (compute) + Neon (Postgres) hosting

## Context
Needs: a public URL available through grading, real Postgres (partial indexes,
row locking), automatic deploy on merge to main, and zero cost.

## Decision
- Backend: Render free web service (Django + gunicorn). Migrations run in the
  start command because the free tier has no shell.
- Frontend: Render static site, which rewrites `/api/*` to the backend so the
  browser sees one origin ([ADR-015](015-session-cookie-auth.md)).
  `CSRF_TRUSTED_ORIGINS` holds the frontend origin and CORS is not used in
  production.
- Database: Neon free Postgres through `DATABASE_URL`.

The deploy check calls `/api/health/` through the frontend origin and expects
JSON, because a missing rewrite returns `index.html` with status 200.

## How we got here
An own server (Contabo with Dokploy) was chosen first. It was dropped for Render
and Neon: no sleeping or expiry on a server of one's own, but backups, patching
and uptime would all be a solo developer's job.

## Alternatives considered
- **Render Postgres (free)**: expires 30 days after creation, before grading.
- **Railway**: a one-time trial credit, then paid.
- **Own server**: see above.

## Trade-offs
- Render free web services sleep after 15 minutes idle and the first request takes
  about a minute. The app shows a waking-up screen
  ([ADR-018](018-splash-instead-of-keep-alive.md)).
- Neon scales to zero after 5 minutes (short delay on the first query). The free
  tier has limited storage and compute hours, a short restore window and no
  long-term backups. Provider limits change over time.
- Free for this project. Production would use a paid Render instance and a paid
  Neon tier.
