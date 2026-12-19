from datetime import timedelta
from unittest.mock import Mock

from backend.app.config import WeatherPolicy
from backend.app.contracts.blanket_run import Weather
from backend.app.jobs import ScheduledJobs
from backend.app.priority import rank


class WeatherCases:
    def test_cache_ttl_replay_alert_priority_and_stale_failure(self):
        self.load()
        provider = Mock()
        policy = WeatherPolicy(ttl_seconds=300, max_age_seconds=1800, timeout_seconds=1, attempts=2)
        jobs = ScheduledJobs(self.repo, provider, policy, lambda: self.now)
        provider.forecast.return_value = Weather(
            temperature_c=15, apparent_temperature_c=15, forecast_min_c=-5,
            observed_at=self.now, source="live", stale=False,
        )

        def refresh(run_id):
            return jobs.weather({"id": run_id}, None)

        def read():
            data = self.repo.snapshot()
            return rank(data.shelters, data.requests, data.urgencies, self.now, self.engine.settings.priority)[0]

        self.assertEqual(refresh("first")["review_shelter_ids"], ["S0"])
        self.assertEqual(refresh("first")["counts"]["live"], 1)
        self.assertEqual(read().priority.weather, 100)
        self.assertEqual(read().weather.source, "live")
        refresh("cache")
        self.assertEqual(read().weather.source, "cached")
        provider.forecast.assert_called_once_with(read().location, 1)
        self.now += timedelta(seconds=301)
        provider.forecast.side_effect = TimeoutError()
        self.assertEqual(refresh("timeout"), {"counts": {"cached": 1, "stale": 1}, "review_shelter_ids": []})
        self.assertEqual(provider.forecast.call_count, 3)
        self.assertTrue(read().weather.stale)
        self.assertIn("stale", read().priority.explanation)
        self.now += timedelta(seconds=1500)
        self.assertEqual(refresh("old")["counts"]["unavailable"], 1)
        self.assertEqual(read().priority.weather, 50)
        provider.forecast.side_effect = None
        provider.forecast.return_value = provider.forecast.return_value.model_copy(
            update={"forecast_min_c": 15, "observed_at": self.now})
        self.assertEqual(refresh("recovered")["review_shelter_ids"], [])
        self.assertEqual(read().priority.weather, 0)
        self.assertFalse(read().weather.stale)
        self.assertEqual(jobs.expiry({}, None), {"released": 0})

    def test_weather_outage_without_cache_marks_unavailable(self):
        self.load()
        provider = Mock()
        provider.forecast.side_effect = TimeoutError()
        jobs = ScheduledJobs(self.repo, provider, WeatherPolicy(), lambda: self.now)
        summary = jobs.weather({"id": "outage"}, None)
        self.assertEqual(summary["counts"]["unavailable"], 1)
        self.assertEqual(provider.forecast.call_count, 2)
        self.assertEqual(self.repo.snapshot().shelters[0].weather.source, "unavailable")
