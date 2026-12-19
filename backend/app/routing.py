"""Full volunteer -> centre -> shelter journeys. No automatic provider fallback."""

from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from threading import Lock
from time import monotonic
from typing import Protocol

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .contracts.blanket_run import Centre, Coordinate, Route, Shelter, Volunteer
from .repositories import RuleViolation


class RouteBudgetExhausted(RuleViolation):
    def __init__(self):
        super().__init__(503, "Routing budget exhausted. Retry with the same key.")


@dataclass
class RouteBudget:
    remaining: int
    deadline: float


_budget: ContextVar[RouteBudget | None] = ContextVar("route_budget", default=None)


@contextmanager
def limit_routes(calls: int, seconds: float):
    # FastAPI copies the request context into its sync worker thread.
    token = _budget.set(RouteBudget(calls, monotonic() + seconds))
    try:
        yield
    finally:
        _budget.reset(token)


def distance(a: Coordinate, b: Coordinate) -> float:
    lat1, lat2 = radians(a.latitude), radians(b.latitude)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(
        radians(b.longitude - a.longitude) / 2
    ) ** 2
    return 12742 * asin(min(1, sqrt(h)))


class RoutingProvider(Protocol):
    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route | None: ...


class SimulatedRouting:
    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route:
        start, pickup, end = volunteer.location, centre.location, shelter.location
        km = distance(start, pickup) + distance(pickup, end)
        return Route(
            distance_km=round(km, 3), duration_minutes=round(km * 60 / 25, 3),
            geometry=[start, pickup, end], source="simulated", calculated_at=datetime.now(timezone.utc),
        )


class AmazonLocationRouting:
    """Inject a geo-routes client. No client or network calls during local startup."""

    def __init__(self, client):
        self.client = client

    @classmethod
    def from_session(cls, session):
        return cls(session.client("geo-routes", config=Config(
            connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 1},
            ignore_configured_endpoint_urls=True,
        )))

    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route | None:
        def point(location):
            return [location.longitude, location.latitude]

        budget = _budget.get()
        if budget is not None:
            if budget.remaining <= 0 or monotonic() >= budget.deadline:
                raise RouteBudgetExhausted()
            budget.remaining -= 1
        mode = {"car": "Car", "van": "Car", "truck": "Truck", "bike": "Scooter"}
        response = self.client.calculate_routes(
            Origin=point(volunteer.location), Destination=point(shelter.location),
            Waypoints=[{"Position": point(centre.location)}], TravelMode=mode[volunteer.vehicle_type],
            LegGeometryFormat="Simple", LegAdditionalFeatures=["Summary"],
        )
        if not response.get("Routes"):
            return None
        geometry = []
        metres = seconds = 0
        legs = response["Routes"][0]["Legs"]
        if len(legs) != 2:
            raise ValueError("Expected one leg on either side of the collection centre")
        for leg in legs:
            overview = leg["VehicleLegDetails"]["Summary"]["Overview"]
            metres += overview["Distance"]
            seconds += overview["Duration"]
            line = leg["Geometry"]["LineString"]
            if not line:
                raise ValueError("Missing route leg geometry")
            for lon, lat, *_ in line:
                location = Coordinate(latitude=lat, longitude=lon)
                if not geometry or geometry[-1] != location:
                    geometry.append(location)
        if len(geometry) < 2:
            return None
        return Route(
            distance_km=metres / 1000, duration_minutes=seconds / 60, geometry=geometry,
            source="amazon_location", calculated_at=datetime.now(timezone.utc),
        )


class JourneyCache:
    def __init__(self, provider: RoutingProvider, ttl: int = 120):
        self.provider = provider
        self.ttl = ttl
        self.entries = OrderedDict()
        self.lock = Lock()

    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route | None:
        points = (volunteer.location, centre.location, shelter.location)
        key = (volunteer.vehicle_type, *((p.latitude, p.longitude) for p in points))
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry[0] > monotonic():
                self.entries.move_to_end(key)
                route = entry[1]
                if route.source == "amazon_location":
                    return route.model_copy(update={"source": "cached"})
                return route
        for attempt in range(2):
            try:
                result = self.provider.route(volunteer, centre, shelter)
                break
            except (OSError, BotoCoreError, ClientError, KeyError, TypeError, ValueError, RuntimeError) as exc:
                if attempt:
                    raise RuleViolation(503, "Routing unavailable. Leave pending for manual review.") from exc
        if result is None or len(result.geometry) < 2:
            return None
        with self.lock:
            self.entries[key] = (monotonic() + self.ttl, result)
            if len(self.entries) > 1024:
                self.entries.popitem(last=False)
        return result
