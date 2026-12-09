#!/usr/bin/env bash
set -o errexit
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "[PennyPilot] Working directory: $(pwd)"
python -c "from config import settings; p = settings.DATABASES['default']['NAME']; print(f'[PennyPilot] Active SQLite database: {p} (exists={p.exists()})')"
python manage.py check
python manage.py migrate --noinput
python -c "import django; django.setup(); from django.db import connection; tables = set(connection.introspection.table_names()); assert 'accounts_user' in tables, 'accounts_user table missing after migrate'; print(f'[PennyPilot] Verified accounts_user exists ({len(tables)} tables ready)')"

if command -v gunicorn >/dev/null 2>&1; then
  exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-1}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 120
else
  exec python -m gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-1}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 120
fi
