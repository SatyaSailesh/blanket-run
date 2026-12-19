"""Explicit forecast refresh. Interactive reads never contact a weather provider."""

import hashlib
from collections import Counter
from datetime import datetime, timezone
from math import isfinite
from typing import Protocol

import httpx

from .config import WeatherPolicy
from .contracts.blanket_run import Coordinate, Shelter, Weather
from .records import WeatherEntry
from .repositories import read_view, RuleViolation, Transaction, WritableRepository
from .rules import unavailable_weather
from .security import Principal


class WeatherProvider(Protocol):
    def forecast(self, point: Coordinate, timeout: float) -> Weather: ...


def _temperature(value) -> float:
    if type(value) not in (float, int) or not isfinite(value) or not -120 <= value <= 100:
        raise ValueError("Invalid Celsius value")
    return float(value)


class OpenMeteo:
    def __init__(self, client: httpx.Client):
        self.client = client

    def forecast(self, point: Coordinate, timeout: float) -> Weather:
        response = self.client.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": point.latitude, "longitude": point.longitude,
            "current": "temperature_2m,apparent_temperature",
            "hourly": "temperature_2m", "forecast_hours": 24,
            "timeformat": "unixtime", "temperature_unit": "celsius",
        }, timeout=timeout)
        response.raise_for_status()
        raw = response.json()
        current = raw["current"]
        hourly = raw["hourly"]["temperature_2m"]
        if not isinstance(hourly, list) or len(hourly) != 24:
            raise ValueError("Incomplete 24-hour forecast")
        return Weather(
            temperature_c=_temperature(current["temperature_2m"]),
            apparent_temperature_c=_temperature(current["apparent_temperature"]),
            forecast_min_c=min(map(_temperature, hourly)),
            observed_at=datetime.fromtimestamp(current["time"], tz=timezone.utc),
            source="live", stale=False,
        )


def as_of(weather: Weather, now: datetime, policy: WeatherPolicy) -> Weather:
    """Bound the age of real forecasts even when scheduled refreshes stop."""
    if weather.source not in {"live", "cached"}:
        return weather
    age = (now - weather.observed_at).total_seconds()
    if age < -900 or age >= policy.max_age_seconds:
        return unavailable_weather(now)
    if age >= policy.ttl_seconds or weather.stale:
        return weather.model_copy(update={"source": "cached", "stale": True})
    return weather


def _fetch(provider, point, now, policy):
    for _ in range(policy.attempts):
        try:
            weather = provider.forecast(point, policy.timeout_seconds)
            if (isinstance(weather, Weather) and weather.source == "live"
                    and not as_of(weather, now, policy).stale):
                return weather
        except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, OverflowError):
            continue
    return None


def _entry(get, key):
    try:
        return get(WeatherEntry, key)
    except RuleViolation as exc:
        if exc.status != 404:
            raise
        return None


def _refresh_one(repo: WritableRepository, provider: WeatherProvider, shelter: Shelter,
                 now: datetime, policy: WeatherPolicy, run_id: str) -> Weather:
    point = shelter.location
    key = hashlib.sha256(f"{point.latitude:.6f},{point.longitude:.6f}".encode()).hexdigest()
    actor = Principal(sub="weather-refresh", role="admin")
    scope = (actor, "refreshWeather", run_id + "/" + shelter.shelter_id, shelter.shelter_id, Weather)
    previous = repo.replay(*scope)
    if previous is not None:
        return previous
    cached = _entry(lambda model, pk: repo.read(model, pk)[0], key)
    fresh = None
    if not cached or as_of(cached.weather, now, policy).stale:
        fresh = _fetch(provider, point, now, policy)

    def save(tx: Transaction):
        current = tx.get(Shelter, shelter.shelter_id)
        if current.location != point or current.status != "active":
            raise RuleViolation(409, "Shelter changed during weather refresh")
        entry = _entry(tx.get, key)
        if fresh and (not entry or fresh.observed_at > entry.weather.observed_at):
            latest = WeatherEntry(location_key=key, fetched_at=now, weather=fresh)
            if entry:
                tx.update(entry, latest)
            else:
                tx.insert(latest)
            reading = fresh
        elif entry:
            if entry.fetched_at > now:
                return current.weather
            reading = as_of(entry.weather.model_copy(update={"source": "cached"}), now, policy)
        else:
            reading = unavailable_weather(now)
        private = tx.details(Shelter, current.shelter_id)
        private["forecast_alert"] = not reading.stale and reading.forecast_min_c <= policy.alert_c
        tx.update(current, current.model_copy(update={"weather": reading}), private)
        return reading

    return repo.execute(*scope, save)


def refresh_weather(repo: WritableRepository, provider: WeatherProvider, now: datetime,
                    policy: WeatherPolicy, run_id: str) -> dict:
    counts = Counter()
    alerts = []
    for shelter in read_view(repo, "refreshWeather").shelters:
        if shelter.status != "active":
            continue
        reading = _refresh_one(repo, provider, shelter, now, policy, run_id)
        counts[reading.source] += 1
        counts["stale"] += int(reading.stale and reading.source == "cached")
        if not reading.stale and reading.forecast_min_c <= policy.alert_c:
            alerts.append(shelter.shelter_id)
    return {"counts": dict(counts), "review_shelter_ids": alerts}
