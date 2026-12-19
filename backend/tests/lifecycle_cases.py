"""Same business and race cases on SQLite and DynamoDB Local."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

from backend.app.contracts.blanket_run import (
    Cancel, Completion, Coordinate, Delivery, Emergency, Handover, LocationUpdate, Pickup,
)
from backend.app.dashboard import build_dashboard
from backend.app.lifecycle import execute_delivery
from backend.app.management import Mutation
from backend.app.records import Reservation, VerificationCode
from backend.app.repositories import RuleViolation
from backend.app.reservations import expire_due
from backend.app.routing import JourneyCache
from backend.app.security import Principal
from backend.app.verification import MAX_FAILURES, VALID_FOR, issue_demo_code
from backend.tests.reservation_cases import ACTOR


def actor(role, identity):
    return Principal(sub=role + "-" + identity, role=role, entity_id=identity)


DRIVER = actor("volunteer", "V0")
CENTRE = actor("centre", "C0")
SHELTER = actor("shelter", "S0")
POINT = Coordinate(latitude=28.62, longitude=77.25)
REPORT = Emergency(reason="vehicle_breakdown", position=POINT, note="Stopped at a safe point")
CANCEL = Cancel(reason="No longer available")


class LifecycleCases:
    def prepare(self, capacities=(50, 50)):
        self.load(capacities=capacities)
        self.task, = self.approve(self.plan()).deliveries
        self.identity = self.task.delivery_id
        self.rid = self.repo.read(Delivery, self.identity)[1]["reservation_id"]

    def act(self, op, user, body=None, key=None):
        write = Mutation(self.repo, user, op, key or uuid4().hex, {"id": self.identity})
        return execute_delivery(write, self.identity, body, self.engine.routes, lambda: self.now)

    def reject(self, status, *args, **kwargs):
        with self.assertRaises(RuleViolation) as failure:
            self.act(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def journey(self):
        self.act("claimDelivery", DRIVER)
        self.act("startPickupJourney", DRIVER)

    def collect(self):
        self.journey()
        return self.act("confirmPickup", CENTRE, Pickup(quantity=30), "pickup")

    def issue(self, backup=""):
        return issue_demo_code(self.repo, DRIVER if backup else SHELTER, self.identity, self.now,
                               backup_id=backup)

    def conservation(self, expected):
        data = self.repo.snapshot()
        dashboard = build_dashboard(data)
        c, s, r = data.centres[0], data.shelters[0], data.requests[0]
        self.assertEqual(c.physical_stock, c.available_blankets + c.reserved_blankets)
        self.assertEqual((c.available_blankets, c.reserved_blankets, dashboard.in_transit_blankets,
                          dashboard.delivered_blankets), expected)
        self.assertEqual(sum(expected), 100)
        self.assertEqual(s.existing_blankets, 20 + dashboard.delivered_blankets)
        self.assertEqual(s.committed_blankets, r.committed_quantity)
        self.assertEqual(s.committed_blankets, c.reserved_blankets + dashboard.in_transit_blankets)
        self.assertEqual(s.unallocated_demand, r.remaining_quantity)
        self.assertEqual(r.remaining_quantity + r.committed_quantity + r.delivered_quantity, 30)
        self.assertEqual(sum(bool(v.active_delivery_id) for v in data.volunteers),
                         int(bool(s.committed_blankets)))

    def test_authorization_sequence_retries_and_exact_pickup(self):
        self.prepare()
        self.reject(403, "claimDelivery", actor("volunteer", "V1"))
        self.reject(403, "claimDelivery", ACTOR)
        self.reject(409, "startPickupJourney", DRIVER)
        self.reject(403, "reportEmergency", actor("volunteer", "V1"), REPORT)
        first = self.act("claimDelivery", DRIVER, key="claim")
        self.assertEqual(first.status, "reserved")
        self.assertEqual(first, self.act("claimDelivery", DRIVER, key="claim"))
        self.reject(409, "claimDelivery", DRIVER)
        self.reject(409, "confirmPickup", CENTRE, Pickup(quantity=30))
        self.assertEqual(self.act("startPickupJourney", DRIVER).status, "en_route_pickup")
        self.reject(403, "confirmPickup", actor("centre", "C2"), Pickup(quantity=30))
        self.reject(409, "confirmPickup", CENTRE, Pickup(quantity=29))
        self.conservation((70, 30, 0, 0))
        picked = self.act("confirmPickup", CENTRE, Pickup(quantity=30), "collect")
        self.assertEqual(picked, self.act("confirmPickup", CENTRE, Pickup(quantity=30), "collect"))
        self.reject(409, "confirmPickup", CENTRE, Pickup(quantity=30))
        self.reject(409, "cancelDelivery", DRIVER, CANCEL)
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["custodian"], "V0")
        self.conservation((70, 0, 30, 0))

    def test_cancellation_releases_exactly_once(self):
        self.prepare()
        self.journey()
        self.reject(403, "cancelDelivery", actor("volunteer", "V1"), CANCEL)
        self.reject(422, "cancelDelivery", DRIVER, Cancel(reason=" "))
        cancelled = self.act("cancelDelivery", DRIVER, CANCEL, "stop")
        self.assertEqual(cancelled.status, "cancelled")
        self.assertEqual(cancelled, self.act("cancelDelivery", DRIVER, CANCEL, "stop"))
        self.reject(409, "cancelDelivery", ACTOR, CANCEL)
        self.assertEqual(expire_due(self.repo, self.task.reservation_expires_at), [])
        self.conservation((100, 0, 0, 0))

    def test_expired_claim_rejected_before_sweep(self):
        self.prepare()
        self.now = self.task.reservation_expires_at
        self.reject(409, "claimDelivery", DRIVER)
        self.assertEqual(expire_due(self.repo, self.now), [self.rid])
        self.conservation((100, 0, 0, 0))

    def test_expired_pickup_rejected_before_sweep(self):
        self.prepare()
        self.journey()
        self.now = self.task.reservation_expires_at
        self.reject(409, "confirmPickup", CENTRE, Pickup(quantity=30))
        self.assertEqual(expire_due(self.repo, self.now), [self.rid])
        self.conservation((100, 0, 0, 0))

    def race_actions(self, *actions):
        barrier = Barrier(len(actions))

        def run(action):
            barrier.wait(timeout=10)
            try:
                return action()
            except RuleViolation as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=len(actions)) as pool:
            return list(pool.map(run, actions))

    def test_concurrent_claim_then_pickup_races_deadline_sweep(self):
        self.prepare()
        results = self.race_actions(*(lambda: self.act("claimDelivery", DRIVER) for _ in range(2)))
        self.assertEqual(results.count(409), 1)
        self.act("startPickupJourney", DRIVER)
        deadline = self.task.reservation_expires_at
        self.now = deadline - timedelta(milliseconds=1)
        picked, released = self.race_actions(
            lambda: self.act("confirmPickup", CENTRE, Pickup(quantity=30)),
            lambda: expire_due(self.repo, deadline),
        )
        if picked == 409:
            self.assertEqual(released, [self.rid])
            self.conservation((100, 0, 0, 0))
        else:
            self.assertEqual(picked.status, "in_transit")
            self.assertEqual(released, [])
            self.conservation((70, 0, 30, 0))

    def test_before_pickup_transfers_same_reservation_and_new_driver_claims(self):
        self.prepare(capacities=(50, 10, 30))
        self.journey()
        report = REPORT.model_copy(update={"reason": "road_blockage"})
        moved = self.act("reportEmergency", DRIVER, report, "help")
        self.assertEqual(moved, self.act("reportEmergency", DRIVER, report, "help"))
        self.assertEqual((moved.status, moved.volunteer_id), ("pending_acceptance", "V2"))
        self.reject(403, "claimDelivery", DRIVER)
        self.act("claimDelivery", actor("volunteer", "V2"))
        hold, = self.repo.due(self.task.reservation_expires_at)
        self.assertEqual((hold.reservation_id, hold.volunteer_id), (self.rid, "V2"))
        self.assertEqual(self.repo.snapshot().volunteers[0].status, "unavailable")
        self.conservation((70, 30, 0, 0))
        self.assertEqual(expire_due(self.repo, hold.expires_at), [self.rid])
        self.conservation((100, 0, 0, 0))

    def test_no_suitable_driver_before_pickup_reopens_request(self):
        self.prepare(capacities=(50, 29))
        report = REPORT.model_copy(update={"reason": "unavailable"})
        cancelled = self.act("reportEmergency", DRIVER, report)
        self.assertEqual(cancelled.status, "cancelled")
        self.assertEqual(self.repo.snapshot().requests[0].status, "pending_allocation")
        self.conservation((100, 0, 0, 0))

    def test_no_backup_after_pickup_preserves_custody(self):
        self.prepare(capacities=(50, 29))
        self.collect()
        self.act("reportEmergency", DRIVER, REPORT)
        task, details = self.repo.read(Delivery, self.identity)
        self.assertEqual((task.status, details["custodian"], details["suggested_backup"]),
                         ("handover_pending", "V0", ""))
        self.reject(409, "cancelDelivery", ACTOR, CANCEL)
        self.reject(409, "confirmHandover", ACTOR, Handover(
            backup_volunteer_id="V1", quantity=30, confirmation_code="invalid"))
        self.assertEqual(expire_due(self.repo, self.task.reservation_expires_at), [])
        self.conservation((70, 0, 30, 0))

    def test_route_failure_and_wrong_backup_cannot_force_a_handover(self):
        self.prepare(capacities=(50, 50, 50))
        self.collect()
        original = self.engine.routes
        failed = Mock()
        failed.route.side_effect = TimeoutError()
        self.engine.routes = JourneyCache(failed)
        pending = self.act("reportEmergency", DRIVER, REPORT)
        self.assertEqual(pending.status, "handover_pending")
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["suggested_backup"], "")
        self.assertEqual(failed.route.call_count, 2)
        transfer = Handover(backup_volunteer_id="V1", quantity=30, confirmation_code=self.issue("V1"))
        self.reject(503, "confirmHandover", ACTOR, transfer)
        self.engine.routes = original
        self.reject(409, "confirmHandover", ACTOR, transfer.model_copy(update={"backup_volunteer_id": "V2"}))
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["custodian"], "V0")
        self.assertFalse(self.repo.read(VerificationCode, self.identity)[0].used)
        self.conservation((70, 0, 30, 0))

    def test_split_receipt_then_cancellation_reopens_only_the_unreceived_quantity(self):
        self.load(capacities=(30, 20), requests=(50,))
        self.task, second = self.approve(self.plan()).deliveries
        self.identity = self.task.delivery_id
        self.collect()
        receipt = Completion(received_quantity=30, confirmation_code=self.issue())
        self.act("completeDelivery", SHELTER, receipt)
        self.identity = second.delivery_id
        self.act("cancelDelivery", ACTOR, CANCEL)
        data = self.repo.snapshot()
        request = data.requests[0]
        self.assertEqual((request.status, request.remaining_quantity, request.delivered_quantity,
                          request.committed_quantity), ("partially_allocated", 20, 30, 0))
        self.assertEqual(data.shelters[0].unallocated_demand, 20)
        self.assertEqual(data.centres[0].available_blankets, 70)
        self.assertEqual(data.centres[0].physical_stock, 70)
        self.assertEqual([c.quantity for c in self.plan().candidates], [20])

    def test_verified_recovery_and_receipt_after_pickup_deadline(self):
        self.prepare()
        self.collect()
        self.now += timedelta(hours=2)
        pos = LocationUpdate(position=POINT, tracking_mode="simulated")
        self.reject(403, "updateLocation", actor("volunteer", "V1"), pos)
        self.assertEqual(self.act("updateLocation", DRIVER, pos).position, POINT)
        self.assertEqual(self.repo.snapshot().volunteers[0].location, POINT)
        pending = self.act("reportEmergency", DRIVER, REPORT)
        self.assertEqual((pending.status, pending.volunteer_id), ("handover_pending", "V0"))
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["suggested_backup"], "V1")
        self.conservation((70, 0, 30, 0))
        transfer = Handover(backup_volunteer_id="V1", quantity=30, confirmation_code=self.issue("V1"))
        self.reject(403, "confirmHandover", DRIVER, transfer)
        self.reject(409, "confirmHandover", ACTOR, transfer.model_copy(update={"quantity": 29}))
        self.reject(409, "confirmHandover", ACTOR, transfer.model_copy(update={"confirmation_code": "bad"}))
        moved = self.act("confirmHandover", ACTOR, transfer, "transfer")
        self.assertEqual(self.act("confirmHandover", ACTOR, transfer, "transfer"), moved)
        self.reject(409, "confirmHandover", ACTOR, transfer)
        self.reject(403, "updateLocation", DRIVER, pos)
        self.assertEqual((moved.volunteer_id, moved.status, moved.route.geometry[1]), ("V1", "in_transit", POINT))
        self.assertEqual(self.repo.read(Delivery, self.identity)[1]["custodian"], "V1")
        self.conservation((70, 0, 30, 0))
        receipt = Completion(received_quantity=30, confirmation_code=self.issue())
        self.reject(403, "completeDelivery", actor("shelter", "S1"), receipt)
        self.reject(409, "completeDelivery", SHELTER, receipt.model_copy(update={"received_quantity": 29}))
        self.reject(409, "completeDelivery", SHELTER,
                    receipt.model_copy(update={"confirmation_code": transfer.confirmation_code}))
        done = self.act("completeDelivery", SHELTER, receipt, "finish")
        self.assertEqual(self.act("completeDelivery", SHELTER, receipt, "finish"), done)
        self.reject(409, "completeDelivery", ACTOR, receipt)
        self.assertEqual((done.status, done.received_quantity), ("delivered", 30))
        self.assertEqual(self.repo.read(Reservation, self.rid)[0].status, "delivered")
        self.assertEqual(self.repo.snapshot().requests[0].status, "fulfilled")
        self.assertEqual(self.repo.snapshot().volunteers[1].status, "available")
        self.conservation((70, 0, 0, 30))

    def test_code_expiry_limit_rotation_and_racing_receipts(self):
        self.prepare()
        self.collect()
        self.reject(409, "completeDelivery", ACTOR, Completion(received_quantity=30, confirmation_code="bad"))
        receipt = Completion(received_quantity=30, confirmation_code=self.issue())
        self.now += VALID_FOR
        self.reject(409, "completeDelivery", ACTOR, receipt)
        new = receipt.model_copy(update={"confirmation_code": self.issue()})
        self.reject(409, "completeDelivery", SHELTER, receipt, "wrong")
        self.reject(409, "completeDelivery", SHELTER, receipt, "wrong")
        self.assertEqual(self.repo.read(VerificationCode, self.identity)[0].attempts, 1)
        for _ in range(MAX_FAILURES - 1):
            self.reject(409, "completeDelivery", ACTOR, receipt)
        self.reject(409, "completeDelivery", ACTOR, new)
        self.conservation((70, 0, 30, 0))
        valid = new.model_copy(update={"confirmation_code": self.issue()})
        results = self.race_actions(*(lambda: self.act("completeDelivery", SHELTER, valid) for _ in range(2)))
        self.assertEqual(results.count(409), 1)
        code = self.repo.read(VerificationCode, self.identity)[0]
        self.assertTrue(code.used)
        self.assertEqual(code.digest, "")
        self.conservation((70, 0, 0, 30))
