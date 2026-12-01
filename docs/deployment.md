# Deployment checklist (Render + Neon)

What to set on Render, and how to prove it works. The app is one backend web
service plus one static site; the static site proxies `/api/*` to the backend
(ADR-014, ADR-015), so the browser only ever talks to the frontend origin.

## Backend web service

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt && python manage.py collectstatic --noinput` |
| Start command | `python manage.py migrate && python manage.py createcachetable && gunicorn config.wsgi` |
| Root directory | `backend` |

`DJANGO_SETTINGS_MODULE=config.settings.prod` selects the production settings.

| Environment variable | Value |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| `SECRET_KEY` | a long random string (never the dev one) |
| `DATABASE_URL` | the Neon connection string |
| `ALLOWED_HOSTS` | `field-dispatch-assistant.onrender.com,field-dispatch-assistant-1.onrender.com` (the backend host, and the frontend host in case the rewrite forwards its Host header) |
| `CSRF_TRUSTED_ORIGINS` | `https://field-dispatch-assistant-1.onrender.com` (the **frontend** origin, with `https://`: that is the `Origin` the browser sends) |
| `CORS_ALLOWED_ORIGINS` | leave unset (same-origin through the rewrite, so CORS is not used) |
| `NUM_PROXIES` | `1` (confirm with the S1-1e spike) |
| `GEOCODER_CLASS` | `geocoding.nominatim.CachedNominatimGeocoder` |
| `NOMINATIM_USER_AGENT` | `FieldDispatch/1.0 (your-email)`, required by the Nominatim usage policy |
| `ROAD_PROVIDER_URL` | unset (straight-line distance and straight lines on the maps). An OSRM-compatible server turns on real road distances (ADR-040) and solid road-following lines on the maps (ADR-048). The public demo server `https://router.project-osrm.org` works for a demo (light use only, no guarantee); use your own server for real use |
| `SECURE_SSL_REDIRECT` | unset (on). Set `false` only to switch the redirect off if it misbehaves |

## Check it after a deploy

```bash
API=https://field-dispatch-assistant-1.onrender.com/api   # through the frontend, like a browser

curl -si $API/health/ | head -1                           # 200
curl -si -c jar $API/auth/csrf/ | grep -i set-cookie      # csrftoken cookie arrives through the rewrite
TOKEN=$(grep csrftoken jar | awk '{print $7}')
curl -si -b jar -H "X-CSRFToken: $TOKEN" -H "Origin: https://field-dispatch-assistant-1.onrender.com" \
  -H "Content-Type: application/json" -d '{"email":"x","password":"y"}' $API/auth/login/ | head -1
#   400 or 401 = CSRF passed and the login was refused. 403 = CSRF_TRUSTED_ORIGINS is wrong.
curl -si http://field-dispatch-assistant.onrender.com/api/skills/ | head -3   # 301 to https
```

In the browser: sign in, reload (session survives), open the Map (tiles load,
pins appear), create a job (address is looked up).

Static files: `/api/docs/` (Swagger) and `/admin/` should be styled, not bare HTML.
That proves Whitenoise and `collectstatic` ran.

## Developer setup

```bash
pip install pre-commit && pre-commit install   # ruff check + format run before every commit
```

CI (`.github/workflows/ci.yml`) also runs `collectstatic` and `check --deploy`
against the production settings, so a broken deploy configuration fails the PR.


Forgotten passwords: a head dispatcher resets anyone's password on the Team page. If the only head dispatcher forgot theirs, run `python manage.py changepassword their@email` in the deploy shell.

## Nightly carry-over (ADR-050)

Unfinished jobs move to the next day by themselves. Render's cron jobs are paid, so the
schedule runs on **GitHub Actions** (free): `.github/workflows/carry-over.yml` runs
`python manage.py carry_over_jobs` every day at 05:15 UTC, against the Neon database.

One-time setup: GitHub repo, Settings, Secrets and variables, Actions, **New repository
secret** named `DATABASE_URL` with the same Neon connection string the web service uses. Test it
with Actions, "Nightly carry-over", **Run workflow**; the log prints one line per organization.

Good to know: GitHub can start a scheduled run some minutes late (harmless: the job uses each
organization's own clock and running it twice changes nothing), and it pauses schedules in a
public repo with no activity for 60 days (press Enable on the Actions tab). Without any
schedule nothing breaks: older jobs wait and the dashboard's "Needs a look" lists the flagged ones.
You can also run it by hand from any shell with the same variables.
