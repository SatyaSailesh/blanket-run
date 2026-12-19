"""Versioned need scoring. Travel cost is considered only after ranking."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .contracts.blanket_run import Priority, Shelter, ShelterRequest

OPEN = {"pending_allocation", "partially_allocated"}


class PriorityPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    weather: float = Field(default=.25, ge=0)
    vulnerability: float = Field(default=.25, ge=0)
    shortage: float = Field(default=.25, ge=0)
    urgency: float = Field(default=.15, ge=0)
    waiting: float = Field(default=.10, gt=0)
    waiting_hours: float = Field(default=48, gt=0)
    high: float = Field(default=80, le=100)
    medium: float = Field(default=50, ge=0)
    mild_c: float = 15
    severe_c: float = 0

    @model_validator(mode="after")
    def thresholds(self):
        if self.medium >= self.high or self.severe_c >= self.mild_c:
            raise ValueError("Invalid priority or temperature thresholds")
        return self


def _percent(fraction: float) -> float:
    return max(0.0, min(100.0, 100 * fraction))


def score(shelter: Shelter, request: ShelterRequest, urgency: str,
          now: datetime, policy: PriorityPolicy) -> Priority:
    weather = shelter.weather
    population = shelter.population
    coldest = min(weather.apparent_temperature_c, weather.forecast_min_c)
    severity = _percent((policy.mild_c - coldest) / (policy.mild_c - policy.severe_c))
    vulnerable = population.total - population.residents_8_59
    # Whole minutes keep successive reads stable while a request is submitted.
    hours = ((now - request.created_at).total_seconds() // 60) / 60
    factors = {
        "weather": 50.0 if weather.source == "unavailable" else severity,
        "vulnerability": _percent(vulnerable / max(1, population.total)),
        "shortage": _percent((shelter.required_blankets - shelter.existing_blankets)
                             / max(1, shelter.required_blankets)),
        "urgency": {"high": 100, "medium": 60, "low": 25}[urgency],
        "waiting": _percent(hours / policy.waiting_hours),
    }
    total = sum(getattr(policy, name) for name in factors)
    weights = {name: getattr(policy, name) / total for name in factors}
    score_value = round(sum(weights[name] * value for name, value in factors.items()), 4)
    level = "high" if score_value >= policy.high else "medium" if score_value >= policy.medium else "low"
    explanation = ", ".join(
        f"{name} {value:.2f} × {weights[name]:.2%}" for name, value in factors.items()
    )
    source = weather.source
    if source == "unavailable":
        source += ", neutral weather, admin review required"
    elif weather.stale:
        source += ", stale, review required"
    return Priority(
        score=score_value, level=level, algorithm_version="v1",
        explanation=f"{request.request_id} ({urgency} urgency, {source}). {explanation}.",
        **{name: round(value, 4) for name, value in factors.items()},
    )


def assess(shelters, requests, urgencies: dict[str, str], now: datetime,
           policy: PriorityPolicy) -> dict[str, Priority]:
    eligible = {s.shelter_id: s for s in shelters if s.status == "active" and s.unallocated_demand}
    priorities = {}
    for request in requests:
        shelter = eligible.get(request.shelter_id)
        if not shelter or request.status not in OPEN or not request.remaining_quantity:
            continue
        priorities[request.request_id] = score(
            shelter, request, urgencies.get(request.request_id, "medium"), now, policy,
        )
    return priorities


def rank(shelters, requests, urgencies: dict[str, str], now: datetime,
         policy: PriorityPolicy) -> list[Shelter]:
    priorities = assess(shelters, requests, urgencies, now, policy)
    by_id = {s.shelter_id: s for s in shelters}
    best = {}
    for request in requests:
        priority = priorities.get(request.request_id)
        if priority is None:
            continue
        shelter = by_id[request.shelter_id]
        key = (-priority.score, request.created_at, request.request_id)
        if shelter.shelter_id not in best or key < best[shelter.shelter_id][0]:
            best[shelter.shelter_id] = key, shelter.model_copy(update={"priority": priority})
    return [s for _, s in sorted(best.values(), key=lambda pair: pair[0])]
