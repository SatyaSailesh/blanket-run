import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from backend.app.contracts.blanket_run import Centre, Coordinate, Route, Shelter, ShelterRequest, Volunteer
from backend.app.matching import propose
from backend.app.priority import PriorityPolicy, rank, score
from backend.app.repositories import RuleViolation, Snapshot
from backend.app.routing import AmazonLocationRouting, JourneyCache, SimulatedRouting
from backend.tests.reservation_cases import example

NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)


class PriorityTests(unittest.TestCase):
    def setUp(self):
        self.s = example(Shelter)
        self.r = example(ShelterRequest)

    def score(self, shelter=None, request=None, urgency="medium", policy=PriorityPolicy()):
        return score(shelter or self.s, request or self.r, urgency, NOW, policy)

    def test_formula_factors_and_configurable_thresholds(self):
        result = self.score()
        self.assertEqual(result.weather, 73.3333)
        self.assertEqual(result.vulnerability, 55)
        self.assertEqual(result.shortage, 80)
        self.assertEqual(result.urgency, 60)
        self.assertEqual(result.waiting, 12.5)
        self.assertAlmostEqual(result.score, 62.3333)
        self.assertEqual(result.level, "medium")
        self.assertIn("simulated", result.explanation)
        self.assertIn("waiting", result.explanation)
        self.assertEqual(self.score(policy=PriorityPolicy(high=60)).level, "high")
        self.assertGreater(self.score(policy=PriorityPolicy(shortage=5)).score, result.score)
        self.assertGreater(self.score(urgency="high").score, result.score)

    def test_vulnerability_and_weather_change_score_but_distance_does_not(self):
        more = self.s.population.model_copy(update={"children_0_7": 40, "residents_8_59": 25})
        cold = self.s.weather.model_copy(update={"forecast_min_c": -8})
        self.assertGreater(self.score(self.s.model_copy(update={"population": more})).score,
                           self.score().score)
        self.assertGreater(self.score(self.s.model_copy(update={"weather": cold})).score,
                           self.score().score)
        remote = self.s.model_copy(update={"location": Coordinate(latitude=42., longitude=-76.)})
        self.assertEqual(self.score(remote), self.score())
        unavailable = self.s.weather.model_copy(update={"source": "unavailable"})
        result = self.score(self.s.model_copy(update={"weather": unavailable}))
        self.assertEqual(result.weather, 50)
        self.assertIn("admin review", result.explanation)

    def test_waiting_fairness_ties_and_distinct_shelters(self):
        earlier = self.r.model_copy(update={"created_at": NOW - timedelta(hours=55)})
        self.assertEqual(self.score(request=earlier).waiting, 100)
        self.assertGreater(self.score(request=earlier).score, self.score().score)
        other = self.s.model_copy(update={"shelter_id": "S002"})
        older = earlier.model_copy(update={
            "request_id": "Z", "shelter_id": "S002", "created_at": NOW - timedelta(hours=70),
        })
        ordered = rank([self.s, other], [self.r, earlier, older], {}, NOW, PriorityPolicy())
        self.assertEqual([s.shelter_id for s in ordered], ["S002", "S001"])
        tied = older.model_copy(update={"created_at": earlier.created_at})
        ordered = rank([other, self.s], [tied, earlier], {}, NOW, PriorityPolicy())
        self.assertEqual([s.shelter_id for s in ordered], ["S001", "S002"])


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.c = example(Centre)
        self.s = example(Shelter, location={"latitude": 28.6, "longitude": 77.3})
        self.v = example(Volunteer, location={"latitude": 28.8, "longitude": 77.2})
        self.r = example(ShelterRequest)
        self.data = Snapshot(centres=[self.c], shelters=[self.s], volunteers=[self.v],
                             requests=[self.r], deliveries=[])

    def test_simulated_geometry_is_complete_and_cache_does_not_relabel_it(self):
        provider = Mock(wraps=SimulatedRouting())
        cache = JourneyCache(provider)
        route = cache.route(self.v, self.c, self.s)
        self.assertEqual(route.geometry, [self.v.location, self.c.location, self.s.location])
        self.assertEqual(cache.route(self.v, self.c, self.s).source, "simulated")
        self.assertEqual(provider.route.call_count, 1)
        cache.route(self.v.model_copy(update={"vehicle_type": "truck"}), self.c, self.s)
        self.assertEqual(provider.route.call_count, 2)

    def test_amazon_waypoint_coordinate_order_both_legs_and_cache(self):
        client = Mock()

        def leg(points, metres, seconds):
            return {
                "Geometry": {"LineString": points},
                "VehicleLegDetails": {"Summary": {"Overview": {"Distance": metres, "Duration": seconds}}},
            }

        client.calculate_routes.return_value = {"Routes": [{"Legs": [
            leg([[77.2, 28.8], [77.1, 28.7]], 12000, 1200),
            leg([[77.1, 28.7], [77.3, 28.6]], 15000, 1800),
        ]}]}
        cache = JourneyCache(AmazonLocationRouting(client))
        route = cache.route(self.v, self.c, self.s)
        self.assertEqual(client.calculate_routes.call_args.kwargs["Waypoints"], [{"Position": [77.1, 28.7]}])
        self.assertEqual(route.geometry, [self.v.location, self.c.location, self.s.location])
        self.assertEqual((route.distance_km, route.duration_minutes, route.source), (27, 50, "amazon_location"))
        self.assertEqual(cache.route(self.v, self.c, self.s).source, "cached")
        self.assertEqual(client.calculate_routes.call_count, 1)

    def test_timeout_retries_are_bounded_and_no_fallback_is_invented(self):
        provider = Mock()
        provider.route.side_effect = TimeoutError()
        with self.assertRaises(RuleViolation) as exc:
            propose(self.data, self.r.request_id, JourneyCache(provider))
        self.assertEqual(exc.exception.status, 503)
        self.assertEqual(provider.route.call_count, 2)
        provider.route.side_effect = None
        provider.route.return_value = None
        self.assertEqual(propose(self.data, self.r.request_id, JourneyCache(provider)), ([], 50))

    def test_provider_cannot_return_only_one_leg(self):
        client = Mock()
        client.calculate_routes.return_value = {"Routes": [{"Legs": [{}]}]}
        cache = JourneyCache(AmazonLocationRouting(client))
        with self.assertRaises(RuleViolation) as failure:
            cache.route(self.v, self.c, self.s)
        self.assertEqual(failure.exception.status, 503)
        self.assertEqual(client.calculate_routes.call_count, 2)

    def test_expansion_past_unreachable_centres_and_fastest_feasible_route(self):
        centres = [self.c.model_copy(update={
            "centre_id": f"C{i}", "location": Coordinate(latitude=28.7 + i / 100, longitude=77.1),
        }) for i in range(7)]
        data = self.data.model_copy(update={"centres": tuple(centres)})
        provider = Mock()
        provider.route.side_effect = lambda v, c, s: None if c.centre_id < "C5" else Route(
            duration_minutes=5 if c.centre_id == "C6" else 8, distance_km=8,
            source="simulated", geometry=[v.location, c.location, s.location], calculated_at=NOW,
        )
        tasks, _ = propose(data, self.r.request_id, JourneyCache(provider))
        self.assertEqual(tasks[0][0].centre_id, "C6")
        self.assertEqual(provider.route.call_count, 7)
