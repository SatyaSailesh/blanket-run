"""Explicit opt-in Open-Meteo refresh for a development database only."""

import json
from uuid import uuid4

import httpx

from backend.app.config import Settings
from backend.app.jobs import ScheduledJobs
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.weather import OpenMeteo


if __name__ == "__main__":
    settings = Settings.load()
    if (settings.app_env != "development" or settings.repository_backend != "sqlite"
            or not settings.database_path.is_file()):
        raise SystemExit("Requires an initialized local development database.")
    with httpx.Client() as client:
        jobs = ScheduledJobs(SQLiteRepository(settings.database_path), OpenMeteo(client), settings.weather)
        print(json.dumps(jobs.weather({"id": uuid4().hex}, None)))
