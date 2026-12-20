"""Full volunteer -> centre -> shelter journeys. Simulation is always labelled."""

import re
import time
from collections import OrderedDict, deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from math import asin, cos, isfinite, radians, sin, sqrt
from random import uniform
from threading import Lock, Timer
from time import monotonic, sleep
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError, ClientError, ConnectionClosedError, ConnectTimeoutError,
    EndpointConnectionError, ReadTimeoutError,
)

from .contracts.blanket_run import Centre, Coordinate, Route, Shelter, Volunteer
from .repositories import RuleViolation
from .route_retention import LIFETIME, utc_now, valid_at


class RouteBudgetExhausted(RuleViolation):
    def __init__(self):
        super().__init__(503, "Routing budget exhausted. Retry with the same key.")


@dataclass
class RouteBudget:
    remaining: int
    deadline: float
    candidates: int


_budget: ContextVar[RouteBudget | None] = ContextVar("route_budget", default=None)


@contextmanager
def limit_routes(calls: int, seconds: float, candidates: int = 250):
    # FastAPI copies the request context into its sync worker thread.
    outer = _budget.get()
    if outer is not None:
        # Lambda may already have set a tighter deadline. Never reset that allowance.
        outer.remaining = min(outer.remaining, calls)
        outer.deadline = min(outer.deadline, monotonic() + seconds)
        outer.candidates = min(outer.candidates, candidates)
        yield
        return
    token = _budget.set(RouteBudget(calls, monotonic() + seconds, candidates))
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


def route_request(volunteer: Volunteer, centre: Centre, shelter: Shelter) -> dict:
    """Routes v2 takes [longitude, latitude]. A stop splits the trip into two legs."""
    def point(location):
        return [location.longitude, location.latitude]

    modes = {"car": "Car", "van": "Car", "truck": "Truck", "bike": "Scooter"}
    return {
        "Origin": point(volunteer.location),
        "Waypoints": [{"Position": point(centre.location)}],
        "Destination": point(shelter.location),
        "TravelMode": modes[volunteer.vehicle_type],
        "DepartNow": True, "OptimizeRoutingFor": "FastestRoute", "MaxAlternatives": 0,
        "LegGeometryFormat": "Simple", "LegAdditionalFeatures": ["Summary"],
    }


def _unsafe(notices) -> bool:
    return any(
        n.get("Impact") == "High" or n["Code"].startswith(("Violated", "PotentialViolated"))
        or n["Code"] in {"SeasonalClosure", "AccuratePolylineUnavailable", "TravelTimeExceedsDriverWorkHours"}
        for n in notices
    )


class AmazonLocationRouting:
    """Amazon Location Routes v2. SDK retries are disabled to count each attempt."""

    def __init__(self, client):
        self.client = client
        self.calls_per_minute = 120
        self.attempts = deque()
        self.lock = Lock()

    def prepare_offline_application(self, calls_per_minute):
        # No environment switch can enable paid application calls in Step 5B.
        # The independent, explicitly approved CLI has its own one-shot client.
        def deny_send(**kwargs):
            raise RuleViolation(503, "Live application routing awaits provider and map review.")

        self.client.meta.events.register_first("before-send.geo-routes.CalculateRoutes", deny_send)
        self.calls_per_minute = calls_per_minute

    def _charge_attempt(self):
        with self.lock:
            now = time.monotonic()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= self.calls_per_minute:
                raise RouteBudgetExhausted()
            self.attempts.append(now)

    @classmethod
    def from_session(cls, session):
        return cls(session.client("geo-routes", config=Config(
            connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 1},
            ignore_configured_endpoint_urls=True,
        )))

    @classmethod
    def from_profile(cls, profile: str, region: str, account: str):
        """Named local profile only. Lambda injects its own execution-role session."""
        if not (profile and profile.strip() and re.fullmatch(r"[a-z]{2}-[a-z]+-\d+", region or "")
                and re.fullmatch(r"[0-9]{12}", account or "")):
            raise ValueError("Amazon Location requires a named profile, region and expected account")
        session = boto3.Session(profile_name=profile, region_name=region)
        sts = session.client("sts", config=Config(
            connect_timeout=3, read_timeout=6, retries={"total_max_attempts": 1},
            ignore_configured_endpoint_urls=True,
        ))
        if sts.get_caller_identity()["Account"] != account:
            raise ValueError("AWS account mismatch")
        return cls.from_session(session)

    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route | None:
        if volunteer.vehicle_type == "none":
            return None
        request = route_request(volunteer, centre, shelter)
        budget = _budget.get()
        if budget is not None:
            if budget.remaining <= 0 or monotonic() >= budget.deadline:
                raise RouteBudgetExhausted()
            budget.remaining -= 1
        self._charge_attempt()
        response = self.client.calculate_routes(**request)
        if response["Routes"] == [] or _unsafe(response.get("Notices", [])):
            return None
        legs = response["Routes"][0]["Legs"]
        if any(leg.get("Type", "Vehicle") != "Vehicle" for leg in legs):
            return None
        if len(legs) != 2:
            raise ValueError("Expected one leg on either side of the collection centre")
        geometry = []
        metres = seconds = 0
        for leg in legs:
            details = leg["VehicleLegDetails"]
            if (_unsafe(details.get("Notices", []))
                    or leg.get("TravelMode", request["TravelMode"]) != request["TravelMode"]):
                return None
            overview = details["Summary"]["Overview"]
            for value in (overview["Distance"], overview["Duration"]):
                if type(value) not in (int, float) or not isfinite(value) or value < 0:
                    raise ValueError("Invalid vehicle leg summary")
            metres += overview["Distance"]
            seconds += overview["Duration"]
            line = leg["Geometry"]["LineString"]
            if len(line) < 2:
                raise ValueError("Missing route leg geometry")
            for lon, lat, *_ in line:
                location = Coordinate(latitude=lat, longitude=lon)
                if not geometry or geometry[-1] != location:
                    geometry.append(location)
        if len(geometry) < 2 or not metres or not seconds:
            return None
        return Route(
            distance_km=metres / 1000, duration_minutes=seconds / 60, geometry=geometry,
            source="amazon_location", calculated_at=datetime.now(timezone.utc),
        )


def _transient(exc: Exception) -> bool:
    if isinstance(exc, ClientError):
        return (exc.response.get("Error", {}).get("Code") in {"ThrottlingException", "InternalServerException"}
                or exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") in {429, 500, 502, 503, 504})
    return isinstance(exc, (TimeoutError, ConnectionClosedError, ConnectTimeoutError,
                            EndpointConnectionError, ReadTimeoutError))


class JourneyCache:
    def __init__(self, provider: RoutingProvider, ttl: int = 120, *, simulate_on_outage: bool = False,
                 clock=utc_now):
        if not 0 <= ttl <= 120:
            raise ValueError("Journey cache lifetime outside 0 to 120 seconds")
        self.provider = provider
        self.ttl = ttl
        self.clock = clock
        self.fallback = SimulatedRouting() if simulate_on_outage else None
        self.entries = OrderedDict()
        self.lock = Lock()
        self.flights = [Lock() for _ in range(32)]
        self.timer = None
        self.next_cleanup = None

    def _schedule(self, now, expiry):
        if not isinstance(self.provider, AmazonLocationRouting):
            return
        if self.timer:
            if self.next_cleanup <= expiry:
                return
            self.timer.cancel()
        self.next_cleanup = expiry
        self.timer = Timer(max(0.01, expiry - now), self.purge_expired)
        self.timer.daemon = True
        self.timer.start()

    def purge_expired(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            now = monotonic()
            keys = [k for k, (expiry, route) in self.entries.items()
                    if expiry <= now or (route and route.source != "simulated"
                                         and not valid_at(route.calculated_at, self.clock()))]
            for key in keys:
                del self.entries[key]
            if self.entries:
                self._schedule(now, min(entry[0] for entry in self.entries.values()))
            return len(keys)

    def route(self, volunteer: Volunteer, centre: Centre, shelter: Shelter) -> Route | None:
        points = (volunteer.location, centre.location, shelter.location)
        key = (volunteer.vehicle_type, *((p.latitude, p.longitude) for p in points))
        budget = _budget.get()
        if budget and isinstance(self.provider, AmazonLocationRouting):
            if budget.candidates <= 0 or monotonic() >= budget.deadline:
                raise RouteBudgetExhausted()
            budget.candidates -= 1
        # Coalesce concurrent lookups for the same journey within this process.
        flight = self.flights[hash(key) % len(self.flights)]
        if not flight.acquire(timeout=max(0, budget.deadline - monotonic()) if budget else 8):
            raise RouteBudgetExhausted()
        try:
            return self._lookup(key, volunteer, centre, shelter)
        finally:
            flight.release()

    def _lookup(self, key, volunteer, centre, shelter):
        with self.lock:
            entry = self.entries.pop(key, None)
            if entry and entry[0] > monotonic():
                route = entry[1]
                if route is None or route.source == "simulated":
                    self.entries[key] = entry
                    return route
                if valid_at(route.calculated_at, self.clock()):
                    self.entries[key] = entry
                    return route.model_copy(update={"source": "cached"})
        for attempt in range(2):
            try:
                result = self.provider.route(volunteer, centre, shelter)
                break
            except (OSError, BotoCoreError, ClientError, LookupError, AttributeError,
                    TypeError, ValueError, RuntimeError) as exc:
                transient = _transient(exc)
                if not attempt and (transient or isinstance(exc, (ValueError, LookupError))):
                    sleep(uniform(.05, .15))
                    continue
                if transient and self.fallback:
                    # Never cache an outage estimate or relabel it as a road route.
                    return self.fallback.route(volunteer, centre, shelter)
                raise RuleViolation(503, "Routing unavailable. Leave pending for manual review.") from exc
        if result is not None and len(result.geometry) < 2:
            raise RuleViolation(503, "Routing returned incomplete geometry.")
        ttl = self.ttl if result is not None else min(self.ttl, 15)
        if result and result.source != "simulated":
            now = self.clock()
            if not valid_at(result.calculated_at, now):
                return None
            ttl = min(ttl, (result.calculated_at + LIFETIME - now).total_seconds())
        if not ttl:
            return result
        with self.lock:
            # Briefly remember unreachable pairs. Errors never enter this cache.
            start = monotonic()
            self.entries[key] = (start + ttl, result)
            if len(self.entries) > 1024:
                self.entries.popitem(last=False)
            self._schedule(start, start + ttl)
        return result
