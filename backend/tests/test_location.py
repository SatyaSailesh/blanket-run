"""Offline Routes v2 integration using synthetic responses and an intercepted SDK transport."""

import json
import os
import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

import boto3
from botocore.awsrequest import AWSResponse
from botocore.exceptions import ClientError, ReadTimeoutError
from botocore.validate import validate_parameters
import httpx
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.config import Settings
from backend.app.contracts.blanket_run import Coordinate, ShelterRequest
from backend.app.factory import create_app
from backend.app.matching import propose
from backend.app.repositories import RuleViolation, Snapshot
from backend.app.routing import (
    AmazonLocationRouting, JourneyCache, RouteBudgetExhausted, limit_routes, route_request,
)
from backend.app.route_retention import LIFETIME
from backend.app.security import Principal
from backend.app.sqlite_repository import SQLiteRepository
from backend.scripts import routing_smoke
from backend.tests.reservation_cases import example
from backend.tests.test_phase2 import API


def response(params, times=(120, 240)):
    """Synthetic input to the real response parser, including the pickup stop."""
    start, stop, end = params["Origin"], params["Waypoints"][0]["Position"], params["Destination"]

    def leg(a, b, distance, seconds):
        midpoint = [(x + y) / 2 for x, y in zip(a, b)]
        return {
            "Type": "Vehicle", "TravelMode": params["TravelMode"],
            "Geometry": {"LineString": [a, midpoint, b]},
            "VehicleLegDetails": {
                "Summary": {"Overview": {"Distance": distance, "Duration": seconds}},
                "Departure": {"Place": {"Position": a}}, "Arrival": {"Place": {"Position": b}},
                "Notices": [], "Incidents": [], "PassThroughWaypoints": [], "Spans": [],
                "AfterTravelSteps": [], "Tolls": [], "TollSystems": [], "TravelSteps": [],
                "TruckRoadTypes": ["1"], "Zones": [],
            },
        }

    return {
        "LegGeometryFormat": "Simple", "Notices": [], "PricingBucket": "Core",
        "Routes": [{"MajorRoadLabels": [], "Legs": [
            leg(start, stop, 1250, times[0]), leg(stop, end, 3750, times[1]),
        ]}],
    }


def validate_contract(name, data):
    schema = {"components": API["components"], "$ref": "#/components/schemas/" + name}
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)


class LocationTests(unittest.TestCase):
    def setUp(self):
        self.trip = routing_smoke.journey()
        self.params = route_request(*self.trip)
        self.client = Mock()
        self.provider = AmazonLocationRouting(self.client)
        self.call = self.client.calculate_routes
        self.call.return_value = response(self.params)
        self.timeout = ReadTimeoutError(endpoint_url="https://offline.invalid")

    def test_dry_run_only_reads_validated_fixtures(self):
        with patch("boto3.Session") as session, patch.object(Settings, "load") as load:
            result = routing_smoke.run()
            self.assertEqual(result["requests_sent"], 0)
            self.assertEqual(result["proposed_request"], self.params)
            session.assert_not_called()
            load.assert_not_called()
        self.assertEqual(self.params["Origin"], [77.04334, 28.58917])
        self.assertEqual(self.params["Waypoints"], [{"Position": [77.09248, 28.62469]}])
        self.assertEqual(self.params["Destination"], [77.11791, 28.64633])
        self.assertEqual(self.params["TravelMode"], "Car")
        self.assertEqual(self.params["LegAdditionalFeatures"], ["Summary"])
        self.assertEqual(self.params["MaxAlternatives"], 0)

    def test_application_gate_stops_real_sdk_before_transport(self):
        session = boto3.Session(region_name="ap-southeast-2", aws_access_key_id=secrets.token_hex(10),
                                aws_secret_access_key=secrets.token_hex(24))
        provider = AmazonLocationRouting.from_session(session)
        self.addCleanup(provider.client.close)
        provider.prepare_offline_application(2)
        with patch.object(provider.client._endpoint.http_session, "send") as transport:
            with self.assertRaisesRegex(RuleViolation, "awaits provider"):
                JourneyCache(provider, simulate_on_outage=True).route(*self.trip)
            transport.assert_not_called()

    def test_maps_v2_standard_style_request_shape_offline(self):
        session = boto3.Session(region_name="ap-southeast-2", aws_access_key_id=secrets.token_hex(10),
                                aws_secret_access_key=secrets.token_hex(24))
        client = session.client("geo-maps")
        self.addCleanup(client.close)
        model = client.meta.service_model.operation_model("GetStyleDescriptor")
        self.assertIn("Standard", model.input_shape.members["Style"].enum)
        with patch.object(client._endpoint.http_session, "send", side_effect=RuntimeError("intercepted")) as send:
            with self.assertRaisesRegex(RuntimeError, "intercepted"):
                client.get_style_descriptor(Style="Standard")
        send.assert_called_once()
        request = send.call_args.args[0]
        url = urlsplit(request.url)
        self.assertEqual((request.method, url.scheme, url.hostname, url.path), (
            "GET", "https", "maps.geo.ap-southeast-2.amazonaws.com", "/v2/styles/Standard/descriptor",
        ))

    def test_budget_limits_include_retries_and_cached_candidates(self):
        cache = JourneyCache(self.provider)
        with limit_routes(3, 5, 2):
            cache.route(*self.trip)
            self.assertEqual(cache.route(*self.trip).source, "cached")
            with self.assertRaises(RouteBudgetExhausted):
                cache.route(*self.trip)
        self.call.assert_called_once()
        self.provider.attempts.clear()
        self.provider.calls_per_minute = 1
        self.call.side_effect = self.timeout
        with patch("backend.app.routing.time.monotonic", return_value=10):
            with self.assertRaises(RouteBudgetExhausted):
                JourneyCache(self.provider, ttl=0, simulate_on_outage=True).route(*self.trip)
        self.assertEqual(self.call.call_count, 2)
        self.call.side_effect = None
        with patch("backend.app.routing.time.monotonic", return_value=70):
            self.assertEqual(self.provider.route(*self.trip).source, "amazon_location")

    def test_single_flight_and_purge_at_original_expiry(self):
        cache = JourneyCache(self.provider)
        with ThreadPoolExecutor(4) as pool:
            routes = list(pool.map(lambda _: cache.route(*self.trip), range(8)))
        self.call.assert_called_once()
        self.assertEqual(sum(r.source == "cached" for r in routes), 7)
        cache.clock = lambda: routes[0].calculated_at + LIFETIME
        self.assertEqual(cache.purge_expired(), 1)
        self.assertFalse(cache.entries)

    def test_invalid_budget_configuration(self):
        for name, value in (("route_candidate_limit", 251), ("route_cache_seconds", 121),
                            ("route_calls_per_minute", 0), ("route_call_limit", 0)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                Settings(**{name: value})

    def test_installed_sdk_validates_shapes_and_sydney_request_without_network(self):
        session = boto3.Session(region_name="ap-southeast-2", aws_access_key_id=secrets.token_hex(10),
                                aws_secret_access_key=secrets.token_hex(24))
        with patch.dict(os.environ, {"AWS_ENDPOINT_URL_GEO_ROUTES": "https://untrusted.invalid"}):
            provider = AmazonLocationRouting.from_session(session)
        client = provider.client
        self.addCleanup(client.close)
        operation = client.meta.service_model.operation_model("CalculateRoutes")
        body = response(self.params)
        validate_parameters(self.params, operation.input_shape)
        validate_parameters(body, operation.output_shape)
        body.pop("PricingBucket")
        raw = Mock()
        raw.stream.return_value = [json.dumps(body).encode()]
        result = AWSResponse("https://offline.invalid", 200,
                             {"x-amzn-requestid": "offline", "x-amz-geo-pricing-bucket": "Core"}, raw)
        config = client.meta.config
        self.assertEqual(config.retries["total_max_attempts"], 1)
        self.assertEqual((config.connect_timeout, config.read_timeout), (1, 2))
        settings = Settings(aws_profile="blanket-run", aws_region="ap-southeast-2")
        with (patch.object(client._endpoint.http_session, "send", return_value=result) as send,
              patch.object(Settings, "load", return_value=settings),
              patch.object(AmazonLocationRouting, "from_profile", return_value=provider)):
            report = routing_smoke.run(live=True)
        send.assert_called_once()
        request, = send.call_args.args
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.url, "https://routes.geo.ap-southeast-2.amazonaws.com/v2/routes")
        self.assertEqual(json.loads(request.body), self.params)
        self.assertEqual(report["pricing_bucket"], "Core")
        self.assertEqual(report["request_id"], "offline")
        self.assertEqual((report["distance_km"], report["duration_minutes"], report["geometry_points"]),
                         (5, 6, 5))

    def test_live_smoke_never_retries_or_falls_back(self):
        settings = Settings(aws_profile="blanket-run", aws_region="ap-southeast-2")
        self.call.side_effect = self.timeout
        with (patch.object(Settings, "load", return_value=settings),
              patch.object(AmazonLocationRouting, "from_profile", return_value=self.provider),
              self.assertRaises(ReadTimeoutError)):
            routing_smoke.run(live=True)
        self.call.assert_called_once_with(**self.params)

    def test_configuration_and_profile_guards(self):
        for changes in (dict(route_call_limit=0), dict(route_call_limit=101),
                        dict(routing_fallback="always"), dict(routing_fallback="simulated"),
                        dict(routing_mode="amazon_location", routing_fallback="simulated", app_env="production")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                Settings(**changes)
        with patch.dict(os.environ, {"ROUTING_MODE": "amazon_location", "ROUTING_FALLBACK": "simulated",
                                     "ROUTE_CALL_LIMIT": "3"}, clear=True):
            settings = Settings.load(None)
            self.assertEqual((settings.route_call_limit, settings.routing_fallback), (3, "simulated"))
        with patch("boto3.Session") as session:
            with self.assertRaises(ValueError):
                AmazonLocationRouting.from_profile("", "ap-southeast-2", "")
            session.assert_not_called()
            sts = session.return_value.client.return_value
            sts.get_caller_identity.return_value = {"Account": "000000000000"}
            with self.assertRaisesRegex(ValueError, "account"):
                AmazonLocationRouting.from_profile("blanket-run", "ap-southeast-2", "111111111111")
            session.return_value.client.assert_called_once()

    def test_supported_vehicle_modes_and_no_vehicle(self):
        v, c, s = self.trip
        for vehicle, mode in (("car", "Car"), ("van", "Car"), ("truck", "Truck"), ("bike", "Scooter")):
            self.call.side_effect = lambda **params: response(params)
            route = self.provider.route(v.model_copy(update={"vehicle_type": vehicle}), c, s)
            self.assertEqual(route.source, "amazon_location")
            self.assertEqual(self.call.call_args.kwargs["TravelMode"], mode)
            validate_contract("Route", route.model_dump(mode="json"))
        self.assertIsNone(self.provider.route(v.model_copy(update={"vehicle_type": "none"}), c, s))
        self.assertEqual(self.call.call_count, 4)

    def test_cache_keeps_calculation_time_and_expires(self):
        cache = JourneyCache(self.provider)
        with patch("backend.app.routing.monotonic", side_effect=[0, 119, 121, 121]):
            first = cache.route(*self.trip)
            hit = cache.route(*self.trip)
            fresh = cache.route(*self.trip)
        self.assertEqual((first.source, hit.source, fresh.source), ("amazon_location", "cached", "amazon_location"))
        self.assertEqual(first.calculated_at, hit.calculated_at)
        self.assertEqual(first.geometry[2], self.trip[1].location)
        self.assertEqual(self.call.call_count, 2)

    def test_negative_cache_and_unusable_routes_never_simulated(self):
        self.call.return_value = {"Routes": []}
        cache = JourneyCache(self.provider, simulate_on_outage=True)
        with patch("backend.app.routing.monotonic", side_effect=[0, 14, 16, 16]):
            for _ in range(3):
                self.assertIsNone(cache.route(*self.trip))
        self.assertEqual(self.call.call_count, 2)
        for notice in ({"Code": "ViolatedBlockedRoad"}, {"Code": "Other", "Impact": "High"}):
            self.call.return_value = response(self.params)
            self.call.return_value["Routes"][0]["Legs"][1]["VehicleLegDetails"]["Notices"] = [notice]
            self.assertIsNone(JourneyCache(self.provider, simulate_on_outage=True).route(*self.trip))

    def test_bad_geometry_and_invalid_totals_rejected(self):
        for bad in ("position", "duration", "short"):
            self.call.return_value = response(self.params)
            leg = self.call.return_value["Routes"][0]["Legs"][1]
            if bad == "position":
                leg["Geometry"]["LineString"][0] = [77, 200]
            elif bad == "duration":
                leg["VehicleLegDetails"]["Summary"]["Overview"]["Duration"] = -5
            else:
                leg["Geometry"]["LineString"] = []
            with self.subTest(bad=bad), self.assertRaises(RuleViolation) as failure:
                JourneyCache(self.provider, simulate_on_outage=True).route(*self.trip)
            self.assertEqual(failure.exception.status, 503)

    def test_access_and_validation_fail_closed_without_retry(self):
        for code in ("AccessDeniedException", "ValidationException"):
            self.call.reset_mock()
            self.call.side_effect = ClientError({"Error": {"Code": code, "Message": "private"}}, "CalculateRoutes")
            with self.assertRaises(RuleViolation) as error:
                JourneyCache(self.provider, simulate_on_outage=True).route(*self.trip)
            self.assertEqual(error.exception.status, 503)
            self.assertNotIn("private", str(error.exception))
            self.call.assert_called_once()

    def test_transient_retry_budgets_and_opt_in_fallback(self):
        throttled = ClientError({"Error": {"Code": "ThrottlingException"}}, "CalculateRoutes")
        cache = JourneyCache(self.provider, simulate_on_outage=True)
        self.call.side_effect = [throttled, self.timeout, response(self.params)]
        with limit_routes(2, 10):
            self.assertEqual(cache.route(*self.trip).source, "simulated")
            with self.assertRaises(RuleViolation):
                cache.route(*self.trip)
        self.assertEqual(self.call.call_count, 2)
        self.assertEqual(cache.route(*self.trip).source, "amazon_location")
        with limit_routes(1, 10):
            self.assertEqual(cache.route(*self.trip).source, "cached")
        self.assertEqual(self.call.call_count, 3)

    def test_full_road_time_beats_nearest_origin_and_short_final_leg(self):
        driver, centre, shelter = self.trip
        request = example(ShelterRequest, shelter_id=shelter.shelter_id)
        near = driver.model_copy(update={"volunteer_id": "near", "location": centre.location})
        small = near.model_copy(update={"volunteer_id": "small", "capacity_blankets": 5})
        busy = driver.model_copy(update={"volunteer_id": "busy", "active_delivery_id": "active"})
        other = centre.model_copy(update={"centre_id": "other", "location": Coordinate(latitude=28.61, longitude=77.09)})
        data = Snapshot(centres=[centre, other], volunteers=[near, small, busy, driver],
                        shelters=[shelter], requests=[request], deliveries=[])

        def fake(**params):
            if params["Origin"] != self.params["Origin"]:
                return response(params, times=(500, 90))
            if params["Waypoints"] == self.params["Waypoints"]:
                return response(params, times=(650, 30))
            return response(params, times=(120, 180))

        self.call.side_effect = fake
        tasks, left = propose(data, request.request_id, JourneyCache(self.provider))
        candidate = tasks[0][0]
        self.assertEqual((candidate.centre_id, candidate.volunteer_id, candidate.quantity, left),
                         ("other", driver.volunteer_id, 50, 0))
        self.assertEqual(candidate.route.duration_minutes, 5)
        self.assertEqual(self.call.call_count, 4)


class LocationAPI(unittest.IsolatedAsyncioTestCase):
    async def test_configured_provider_budget_and_wire_contract_through_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = SQLiteRepository(Path(folder) / "db.sqlite3")
            driver, centre, shelter = routing_smoke.journey()
            with repo._transaction(write=True, setup=True) as tx:
                for item in (driver, centre, shelter):
                    tx.insert(item)
                tx.insert(driver.model_copy(update={
                    "volunteer_id": "second", "contact_number": "DEMO-second",
                    "location": Coordinate(latitude=28.7, longitude=77.3),
                }))
                tx.insert(example(ShelterRequest, shelter_id=shelter.shelter_id), {"urgency": "medium"})
            auth = Mock()
            auth.authenticate.return_value = Principal(sub="operator", role="admin")
            settings = Settings(routing_mode="amazon_location", route_call_limit=1,
                                aws_profile="blanket-run", aws_region="ap-southeast-2",
                                aws_expected_account="000000000000")
            with patch("boto3.Session") as session:
                sts, client = Mock(), Mock()
                sts.get_caller_identity.return_value = {"Account": settings.aws_expected_account}
                session.return_value.client.side_effect = [sts, client]
                client.calculate_routes.side_effect = lambda **params: response(params)
                app = create_app(settings, repository=repo, identity_provider=auth)
                session.assert_called_once_with(profile_name="blanket-run", region_name="ap-southeast-2")
                self.assertEqual([c.args[0] for c in session.return_value.client.call_args_list], ["sts", "geo-routes"])
                client.calculate_routes.assert_not_called()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost/api/v1/",
                                         headers={"Authorization": "Bearer synthetic"}) as http:
                before = repo.snapshot()
                args = {"json": {"request_id": "REQ001"}, "headers": {"Idempotency-Key": "preview"}}
                preview = await http.post("allocations", **args)
                self.assertEqual(preview.status_code, 200)
                plan = preview.json()
                validate_contract("AllocationPlan", plan)
                self.assertEqual(plan["candidates"][0]["route"]["source"], "amazon_location")
                self.assertEqual((await http.post("allocations", **args)).json(), plan)
                self.assertEqual(repo.snapshot(), before)
                result = await http.post("allocations/approve", json={"plan_id": plan["plan_id"]},
                                         headers={"Idempotency-Key": "approve"})
                validate_contract("AllocationResult", result.json())
                delivery, = result.json()["deliveries"]
                self.assertEqual(delivery["route"], plan["candidates"][0]["route"])
                self.assertEqual(delivery["tracking_mode"], "simulated")
                self.assertEqual((await http.get("deliveries/" + delivery["delivery_id"])).json(), delivery)
                self.assertEqual((await http.get("map")).json()["deliveries"], [delivery])
                repo_time = repo.route_clock()
                repo.route_clock = lambda: repo_time + LIFETIME
                expired = (await http.get("deliveries/" + delivery["delivery_id"])).json()
                validate_contract("Delivery", expired)
                self.assertEqual(expired["route"]["geometry"], [])
                self.assertEqual((await http.get("map")).json()["deliveries"], [expired])
                replay = await http.post("allocations", **args)
                validate_contract("AllocationPlan", replay.json())
                self.assertEqual(replay.json()["candidates"][0]["route"], expired["route"])
                self.assertEqual(replay.headers["cache-control"], "no-store")
                client.calculate_routes.assert_called_once()
