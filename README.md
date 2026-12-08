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
python backend\manage.py test accounts expenses budgets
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

## Architecture and data model

- [Architecture](docs/architecture.md)
- [Database schema](docs/database-schema.md)
