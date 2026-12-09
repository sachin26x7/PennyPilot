#!/usr/bin/env bash
set -o errexit
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "[PennyPilot] Working directory: $(pwd)"
ACTIVE_DATABASE_PATH="$(python -c "from config import settings; print(settings.DATABASES['default']['NAME'])")"
export DATABASE_PATH="$ACTIVE_DATABASE_PATH"
if [[ -f "$ACTIVE_DATABASE_PATH" ]]; then
  DATABASE_EXISTS=true
else
  DATABASE_EXISTS=false
fi
echo "[PennyPilot] Active SQLite database: $ACTIVE_DATABASE_PATH (exists=$DATABASE_EXISTS)"
if [[ "${RENDER:-}" == "true" || -n "${RENDER_EXTERNAL_HOSTNAME:-}" ]] && [[ ! -f "$ACTIVE_DATABASE_PATH" ]]; then
  echo "[PennyPilot] Refusing to initialize a missing production database at $ACTIVE_DATABASE_PATH. Restore the existing database to the persistent disk before deploying." >&2
  exit 1
fi
python manage.py check
python manage.py migrate --noinput
python -c "import django; django.setup(); from django.db import connection; tables = set(connection.introspection.table_names()); assert 'accounts_user' in tables, 'accounts_user table missing after migrate'; print(f'[PennyPilot] Verified accounts_user exists ({len(tables)} tables ready)')"

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-1}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout 120
