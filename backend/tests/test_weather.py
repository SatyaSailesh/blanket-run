import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from backend.app.config import WeatherPolicy
from backend.app.contracts.blanket_run import Coordinate
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.weather import OpenMeteo, as_of
from backend.tests.reservation_cases import ReservationCases
from backend.tests.weather_cases import WeatherCases


class SQLiteWeather(WeatherCases, unittest.TestCase):
    load = ReservationCases.load

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = SQLiteRepository(Path(folder.name, "test.sqlite3"))
        with self.repo._transaction(setup=True):
            pass


class ProviderTests(unittest.TestCase):
    def test_open_meteo_fields_timeout_and_forecast_window(self):
        now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
        payload = {
            "current": {"time": now.timestamp(), "temperature_2m": 6.5, "apparent_temperature": 4.5},
            "hourly": {"temperature_2m": [6] * 23 + [-2]},
        }

        def handle(request):
            self.assertEqual(request.url.host, "api.open-meteo.com")
            self.assertEqual(request.url.params["forecast_hours"], "24")
            self.assertEqual(request.url.params["latitude"], "28.6")
            self.assertEqual(request.extensions["timeout"]["read"], 2)
            return httpx.Response(200, json=payload)

        point = Coordinate(latitude=28.6, longitude=77.2)
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            provider = OpenMeteo(client)
            weather = provider.forecast(point, 2)
            self.assertEqual(weather.observed_at, now)
            self.assertEqual((weather.temperature_c, weather.apparent_temperature_c, weather.forecast_min_c),
                             (6.5, 4.5, -2))
            self.assertTrue(as_of(weather, now + timedelta(hours=1), WeatherPolicy()).stale)
            self.assertEqual(as_of(weather, now + timedelta(hours=7), WeatherPolicy()).source, "unavailable")
            payload["hourly"]["temperature_2m"][1] = None
            with self.assertRaises(ValueError):
                provider.forecast(point, 2)
            payload["hourly"]["temperature_2m"] = []
            with self.assertRaises(ValueError):
                provider.forecast(point, 2)
