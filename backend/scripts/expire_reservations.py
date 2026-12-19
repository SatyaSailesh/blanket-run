"""Local one-shot expiry sweep. The same job function accepts an injected repository."""

from datetime import datetime, timezone

from backend.app.config import Settings
from backend.app.reservations import expire_due
from backend.app.sqlite_repository import SQLiteRepository


if __name__ == "__main__":
    settings = Settings.load()
    if (settings.app_env != "development" or settings.repository_backend != "sqlite"
            or not settings.database_path.is_file()):
        raise SystemExit("Select an initialized local development database.")
    released = expire_due(SQLiteRepository(settings.database_path), datetime.now(timezone.utc))
    print(f"Released {len(released)} expired reservation(s).")
