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

Configure the existing Render **Web Service** with:

- **Root Directory:** `backend`
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `bash start.sh`
- **Health Check Path:** `/api/health/`
- **Persistent Disk:** name `pennypilot-data`, mount path `/var/data`, size at
  least `1 GB` (use a Render instance plan that supports persistent disks)
- **Environment variable:** `DATABASE_PATH=/var/data/db.sqlite3`

`start.sh` resolves the configured path once, exports that exact absolute path
for every Django management command, checks the application, applies all
pending migrations, verifies `accounts_user`, and only then starts Gunicorn.
Do not configure a separate pre-deploy migration command or a different
Gunicorn-only start command. Render's persistent disk must be mounted before
the service starts; settings deliberately fail instead of falling back to an
ephemeral database when the Render disk configuration is missing.

The backend defaults to the existing local SQLite database at
`backend/db.sqlite3`. Render uses only `/var/data/db.sqlite3`; the settings
reject other Render paths. The startup script also refuses to create a new
production SQLite file if that file is missing. Before switching an existing
service to the disk, back up its current database, stop writes, copy the
database to `/var/data/db.sqlite3` on the mounted disk, and confirm the copy is
present before deploying. Do not copy a live SQLite file while the application
is writing to it. If the production database is missing, restore the backup
first; do not remove the startup guard to make deployment proceed.

Once the existing database is on the persistent disk, every deployment
automatically applies the checked-in migrations to it before serving traffic.
`migrate` applies only unapplied migrations and does not reset or replace the
database. The existing `accounts.0001_initial` migration creates
`accounts_user`; `accounts` migrations `0002`–`0005` are subsequent changes,
and `0005` drops only the obsolete `EmailVerification` table.

The checked-in settings currently support SQLite only; switching to a managed
PostgreSQL database requires adding a PostgreSQL driver and database URL
configuration first.

Set these Render environment variables (never commit their values):

- `DJANGO_SECRET_KEY`: a unique, random production secret.
- `DJANGO_DEBUG`: `false`.
- `DJANGO_ALLOWED_HOSTS`: comma-separated hostnames if
  `RENDER_EXTERNAL_HOSTNAME` does not cover the service's public hostname.
- `DATABASE_PATH`: required on Render and must be
  `/var/data/db.sqlite3`; local development leaves it unset to keep using
  `backend/db.sqlite3`.
- `CORS_ALLOWED_ORIGINS`: the browser-facing frontend origin(s); not needed
  when the frontend accesses the API only through the same-origin Netlify
  proxy.
- `GROQ_API_KEY`: required to use Groq-powered chat and image receipt OCR.
- `AI_PROVIDER`: `groq` when using `GROQ_API_KEY` (optional; inferred when a
  Groq key is present).
Email settings (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`,
`DJANGO_DEFAULT_FROM_EMAIL`) are optional unless an email feature is enabled.
`FRONTEND_URL` is only needed for email links. The backend reads the older
`BASE_URL` name for AI endpoint compatibility; prefer `AI_BASE_URL` if a
custom compatible provider URL is needed.

## Architecture and data model

- [Architecture](docs/architecture.md)
- [Database schema](docs/database-schema.md)
