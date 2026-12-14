"""Run checks in generated PostgreSQL schemas, leaving demo records untouched."""

import os
import subprocess
import sys

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    if settings.app_env != "development":
        raise SystemExit("PostgreSQL fixture checks require APP_ENV=development")
    environment = os.environ.copy()
    environment["TEST_POSTGRES_URL"] = settings.database_url.get_secret_value()
    raise SystemExit(subprocess.call([sys.executable, "-m", "pytest", "-q"], env=environment))


if __name__ == "__main__":
    main()
