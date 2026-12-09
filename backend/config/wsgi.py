import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

from django.conf import settings  # noqa: E402

_db_path = settings.DATABASES["default"]["NAME"]
logging.getLogger("pennypilot.startup").warning(
    "PennyPilot WSGI initialized with SQLite database: %s (exists=%s)",
    _db_path,
    os.path.exists(_db_path),
)
