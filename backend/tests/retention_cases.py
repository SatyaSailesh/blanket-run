"""Shared SQLite and DynamoDB Local cases. All road values are fabricated test inputs."""

import json
from datetime import timedelta
from unittest.mock import Mock

from jsonschema import Draft202012Validator, FormatChecker

from backend.app.contracts.blanket_run import (
    AllocationPlan, Completion, Coordinate, Delivery, Handover, Pickup, Route,
)
from backend.app.dashboard import build_analytics
from backend.app.jobs import ScheduledJobs
from backend.app.repositories import RuleViolation
from backend.app.route_retention import LIFETIME, export_data
from backend.tests.lifecycle_cases import ACTOR, CENTRE, DRIVER, REPORT, SHELTER
from backend.tests.test_phase2 import API


class RetentionCases:
    def load_road(self):
        self.load(capacities=(50, 50))
        self.repo.route_clock = lambda: self.now
        self.enable_routes()

        def journey(volunteer, centre, shelter):
            return Route(
                distance_km=123.4567, duration_minutes=98.7654,
                geometry=[volunteer.location, Coordinate(latitude=28.691234, longitude=77.25),
                          centre.location, shelter.location],
                source="cached" if centre.location == REPORT.position else "amazon_location",
                calculated_at=self.now,
            )

        self.engine.routes = Mock()
        self.engine.routes.route.side_effect = journey

    def assert_empty(self, route, source="amazon_location"):
        self.assertEqual((route.geometry, route.distance_km, route.duration_minutes, route.source),
                         ([], 0, 0, source))
        schema = {"components": API["components"], "$ref": "#/components/schemas/Route"}
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(route.model_dump(mode="json"))

    def assert_clean(self, text):
        for fragment in ("28.691234", "123.4567", "98.7654", "minutes_per_blanket", "progress_percent"):
            self.assertNotIn(fragment, text)

    def test_road_lifecycle_handover_expiry_replay_and_physical_purge(self):
        self.load_road()
        start = self.now
        plan = self.plan(key="preview")
        self.assertEqual(plan, self.plan(key="preview"))
        self.task, = self.approve(plan, "approval").deliveries
        self.identity = self.task.delivery_id
        self.assertEqual(self.task.route, plan.candidates[0].route)
        self.collect()
        self.conservation((70, 0, 30, 0))
        self.now += timedelta(hours=1)
        self.act("reportEmergency", DRIVER, REPORT, "report")
        transfer = Handover(backup_volunteer_id="V1", quantity=30, confirmation_code=self.issue("V1"))
        moved = self.act("confirmHandover", ACTOR, transfer, "handover")
        self.assertEqual((moved.volunteer_id, moved.route.source), ("V1", "cached"))
        self.assertEqual(self.repo.purge_routes(), 0)
        self.assert_clean(self.operational_dump())
        self.assert_clean(json.dumps(export_data(self.repo.snapshot())))
        self.assert_empty(Route.model_validate_json(json.dumps(export_data(moved)["route"])), "cached")
        self.now = start + LIFETIME - timedelta(microseconds=1)
        self.assertEqual(self.plan(key="preview"), plan)
        self.now = start + LIFETIME
        # Reads fail closed even if no cleanup worker has ever run.
        self.assertGreaterEqual(self.payload_count(), 2)
        self.assert_empty(self.repo.read(AllocationPlan, plan.plan_id)[0].candidates[0].route)
        self.assert_empty(self.plan(key="preview").candidates[0].route)
        replay, = self.approve(plan, "approval").deliveries
        self.assertEqual((replay.delivery_id, replay.route.calculated_at), (self.identity, start))
        self.assert_empty(replay.route)
        self.assert_empty(self.act("confirmPickup", CENTRE, Pickup(quantity=30), "pickup").route)
        self.assert_empty(self.act("reportEmergency", DRIVER, REPORT, "report").route)
        self.assertEqual(self.repo.read(Delivery, self.identity)[0], moved)
        job = ScheduledJobs(self.repo, Mock(), Mock())
        self.assertGreater(job.route_cleanup({}, None)["deleted_routes"], 0)
        self.assertEqual(self.repo.purge_routes(), 0)
        self.assertGreater(self.payload_count(), 0)
        self.now += timedelta(hours=1)
        self.assert_empty(self.repo.snapshot().deliveries[0].route, "cached")
        self.assert_empty(self.act("confirmHandover", ACTOR, transfer, "handover").route, "cached")
        self.assertGreater(self.repo.purge_routes(), 0)
        self.assertEqual(self.payload_count(), 0)
        # Losing the estimate cannot release a hold, revert custody or block a receipt.
        self.conservation((70, 0, 30, 0))
        receipt = Completion(received_quantity=30, confirmation_code=self.issue())
        done = self.act("completeDelivery", SHELTER, receipt, "complete")
        self.assertEqual(done, self.act("completeDelivery", SHELTER, receipt, "complete"))
        self.assert_empty(done.route, "cached")
        self.conservation((70, 0, 0, 30))
        analytics = build_analytics(self.repo.snapshot(), 0)
        self.assertEqual((analytics.confirmed_deliveries, analytics.total_distance_km), (1, 0))
        self.assertNotIn("total_distance_km", export_data(analytics))
        self.assert_clean(self.operational_dump())
        self.assertEqual(self.payload_count(), 0)

    def test_missing_road_prevents_approval_preserves_replay(self):
        self.load_road()
        plan = self.plan(key="preview")
        self.assertEqual(self.payload_count(), 1)
        self.drop_payloads()
        self.assert_empty(self.plan(key="preview").candidates[0].route)
        before = self.repo.snapshot()
        with self.assertRaisesRegex(RuleViolation, "Road estimate expired"):
            self.approve(plan)
        self.assertEqual(before, self.repo.snapshot())

    def test_failed_road_write_rolls_back_custody_code_inventory_and_replay(self):
        self.load_road()
        self.task, = self.approve(self.plan()).deliveries
        self.identity = self.task.delivery_id
        self.collect()
        self.act("reportEmergency", DRIVER, REPORT)
        transfer = Handover(backup_volunteer_id="V1", quantity=30, confirmation_code=self.issue("V1"))
        before = self.repo.snapshot()
        count = self.payload_count()
        with self.reject_road_writes(), self.assertRaises(RuleViolation):
            self.act("confirmHandover", ACTOR, transfer, "handover")
        self.assertEqual(before, self.repo.snapshot())
        self.assertEqual(count, self.payload_count())
        self.conservation((70, 0, 30, 0))
        moved = self.act("confirmHandover", ACTOR, transfer, "handover")
        self.assertEqual(moved.volunteer_id, "V1")
        self.assertEqual(moved, self.act("confirmHandover", ACTOR, transfer, "handover"))
        self.conservation((70, 0, 30, 0))

    def test_reassignment_before_pickup_does_not_extend_preview(self):
        self.load_road()
        plan = self.plan(key="preview")
        self.task, = self.approve(plan, "approve").deliveries
        self.identity = self.task.delivery_id
        self.now += timedelta(minutes=1)
        moved = self.act("reportEmergency", DRIVER, REPORT, "report")
        self.assertEqual(moved.volunteer_id, "V1")
        self.conservation((70, 30, 0, 0))
        self.now = self.task.route.calculated_at + LIFETIME
        self.assertGreater(self.repo.purge_routes(), 0)
        self.assert_empty(self.plan(key="preview").candidates[0].route)
        self.assertEqual(self.repo.read(Delivery, self.identity)[0], moved)
        self.assert_clean(self.operational_dump())
        self.now += timedelta(minutes=1)
        self.assertGreater(self.repo.purge_routes(), 0)
        self.assert_empty(self.act("reportEmergency", DRIVER, REPORT, "report").route)
        self.assertEqual(self.payload_count(), 0)
