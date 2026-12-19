"""Shared checks for the offline dataset and transactional API."""

import re
from datetime import datetime

from .contracts.blanket_run import Population, Priority, Weather


def contact_key(value: str) -> str:
    return re.sub(r"[\s().+-]", "", value).casefold()


def population_valid(population: Population) -> bool:
    return population.total == sum(population.model_dump(exclude={"total"}).values())


def demand(required: int, existing: int, committed: int = 0) -> int:
    return max(0, required - existing - committed)


def valid_capacity(vehicle: str, capacity: int) -> bool:
    return capacity == 0 if vehicle == "none" else capacity > 0


def unscored() -> Priority:
    # v1 requires a complete Priority even before the scoring phase.
    return Priority(
        score=0, level="low", weather=0, vulnerability=0, shortage=0, urgency=0, waiting=0,
        explanation="Awaiting assessment. No priority score has been calculated.",
        algorithm_version="unscored",
    )


def unavailable_weather(now: datetime) -> Weather:
    return Weather(
        temperature_c=0, apparent_temperature_c=0, forecast_min_c=0,
        observed_at=now, source="unavailable", stale=True,
    )
