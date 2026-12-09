# AI Expense Analyzer

AI Expense Analyzer is a personal finance application for tracking expenses,
managing budgets, and understanding spending patterns.

## Project status

Development is being completed in phases. **Phases 1–6 are implemented:**
architecture and schema, Django models and authentication including email
verification, expense CRUD, budget APIs/calculations, and a responsive React
foundation with routing, profile settings, plus the real-data dashboard and
transaction management UI. AI features and reports remain.

## Backend quick start

Requirements: Python 3.12 or newer.

From the repository root in PowerShell:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
$env:DJANGO_SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
$env:DJANGO_DEBUG = "true"
python backend\manage.py migrate
python backend\manage.py runserver
```

The API is available at `http://127.0.0.1:8000/api/`. See
[authentication endpoints](docs/api.md) for request examples and the endpoint
list. Never use development `DEBUG` settings or a development secret in
production. Settings read secrets and allowed origins from environment
variables; `backend/.env.example` lists supported variables.

Password reset emails use Django's console backend by default, so local reset
links appear in the backend terminal. To deliver email, select Django's SMTP
backend in `backend/.env` and configure the SMTP host, port, TLS mode,
username, password, and sender address. Set `FRONTEND_URL` to the frontend
origin so emailed reset links return to the correct app.

Run backend checks and tests from the repository root:

```powershell
$env:DJANGO_SECRET_KEY = "test-only-secret-key"
$env:DJANGO_DEBUG = "true"
python backend\manage.py check
python backend\manage.py test accounts expenses budgets analytics ai_insights reports
```

## Frontend quick start

Start the backend with the instructions above, then in another PowerShell
window:

```powershell
cd frontend
npm install
npm run dev
```

The Vite development server proxies `/api/` to the local Django server at
`http://127.0.0.1:8000` when `VITE_API_BASE_URL` is unset or `/api/`. To run
the local frontend against the deployed API instead, set
`VITE_API_BASE_URL=https://pennypilot-69vp.onrender.com/`; Django allows the
local Vite origin for CORS. Run `npm run build` and `npm run lint` from
`frontend` to validate the frontend.

The Netlify production config proxies `/api/*` to the Django API at
`https://pennypilot-69vp.onrender.com/api/:splat`. Set Netlify's
`VITE_API_BASE_URL` to `/api/` (or leave it unset) so requests use this
same-origin proxy too. If the backend host changes, update the destination in
`netlify.toml`. Django includes Render's `RENDER_EXTERNAL_HOSTNAME` in
`ALLOWED_HOSTS` automatically; for other hosts, set `DJANGO_ALLOWED_HOSTS`
to a comma-separated allowlist. Add any additional browser origins to
`CORS_ALLOWED_ORIGINS` as a comma-separated list.

## Render backend deployment

The backend defaults to SQLite at `backend/db.sqlite3`. Render's service
filesystem is not persistent unless a persistent disk is attached. To retain
SQLite, attach a disk mounted at `/var/data` and set `DATABASE_PATH` to
`/var/data/db.sqlite3`. Back up and copy the existing production database to
that disk before switching `DATABASE_PATH`; do not point the running service
at a new empty database if production data must be retained. Without a
persistent disk, this SQLite configuration is not safe for production.

For the current auth 500, back up the existing production database, then run
`python manage.py migrate --noinput` in the Render Shell from the backend
service root. This applies the checked-in migrations to that database; it
does not reset or replace it. If that command reports a database connection
or filesystem error, resolve that before restarting the service. After
attaching a disk and copying the existing database to it, set `DATABASE_PATH`
and run migrations against that selected file too. One existing migration
drops the obsolete `EmailVerification` table; the user, expense, and budget
tables are not dropped.

For future deployments, configure Render to run migrations before Gunicorn,
or use its pre-deploy command if available. For a service rooted at `backend`,
the start command is:

```sh
python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
```

The checked-in settings currently support SQLite only; switching to a managed
PostgreSQL database requires adding a PostgreSQL driver and database URL
configuration first.

Set these Render environment variables (never commit their values):

- `DJANGO_SECRET_KEY`: a unique, random production secret.
- `DJANGO_DEBUG`: `false`.
- `DJANGO_ALLOWED_HOSTS`: comma-separated hostnames if
  `RENDER_EXTERNAL_HOSTNAME` does not cover the service's public hostname.
- `CORS_ALLOWED_ORIGINS`: the browser-facing frontend origin(s); not needed
  when the frontend accesses the API only through the same-origin Netlify
  proxy.
- `GROQ_API_KEY`: required to use Groq-powered chat and image receipt OCR.
- `AI_PROVIDER`: `groq` when using `GROQ_API_KEY` (optional; inferred when a
  Groq key is present).
- `DATABASE_PATH`: only when SQLite is on a mounted persistent disk.

Email settings (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`,
`DJANGO_DEFAULT_FROM_EMAIL`) are optional unless an email feature is enabled.
`FRONTEND_URL` is only needed for email links. The backend reads the older
`BASE_URL` name for AI endpoint compatibility; prefer `AI_BASE_URL` if a
custom compatible provider URL is needed.

## Architecture and data model

- [Architecture](docs/architecture.md)
- [Database schema](docs/database-schema.md)
