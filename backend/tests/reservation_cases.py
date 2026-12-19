"""Storage-independent contention scenarios, also run against DynamoDB Local."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

from backend.app.allocation import Allocator
from backend.app.config import FIXTURES, Settings
from backend.app.contracts.blanket_run import (
    AllocationApprove, AllocationInput, Centre, Delivery, RequestCreate, Shelter, ShelterRequest, Volunteer,
)
from backend.app.management import Mutation
from backend.app.records import Reservation
from backend.app.repositories import RuleViolation
from backend.app.reservations import expire_due
from backend.app.routing import JourneyCache, SimulatedRouting
from backend.app.security import Principal

EXAMPLES = json.loads((FIXTURES.parent / "entities.json").read_text(encoding="utf-8"))
ACTOR = Principal(sub="operator", role="admin")


def example(model, **changes):
    return model.model_validate_json(json.dumps({**EXAMPLES[model.__name__], **changes}))


def mutation(repo, operation, key=None):
    return Mutation(repo, ACTOR, operation, key or uuid4().hex, {})


class ReservationCases:
    def load(self, stocks=(100,), capacities=(50,), requests=(30,), *, shared_demand=None):
        self.now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
        self.engine = Allocator(Settings(), JourneyCache(SimulatedRouting()), lambda: self.now)

        def insert(tx):
            for i, amount in enumerate(stocks):
                centre = example(
                    Centre, centre_id=f"C{i}", contact_number=f"DEMO-C{i}",
                    physical_stock=amount, available_blankets=amount, reserved_blankets=0,
                )
                tx.insert(centre)
            for i, amount in enumerate(capacities):
                tx.insert(example(
                    Volunteer, volunteer_id=f"V{i}", contact_number=f"DEMO-V{i}",
                    capacity_blankets=amount, vehicle_type="truck",
                ))
            for i, amount in enumerate(requests):
                sid = "S0" if shared_demand is not None else f"S{i}"
                if i == 0 or shared_demand is None:
                    outstanding = shared_demand if shared_demand is not None else amount
                    tx.insert(example(
                        Shelter, shelter_id=sid, contact_number=f"DEMO-{sid}",
                        required_blankets=outstanding + 20, existing_blankets=20,
                        committed_blankets=0, unallocated_demand=outstanding,
                    ))
                tx.insert(example(
                    ShelterRequest, request_id=f"R{i}", shelter_id=sid, requested_quantity=amount,
                    remaining_quantity=amount, committed_quantity=0, delivered_quantity=0,
                    status="pending_allocation",
                ), {"urgency": "medium"})
            return centre

        self.repo.execute(ACTOR, "setup", "initial", "setup", Centre, insert)

    def plan(self, request_id="R0", key=None):
        return self.engine.preview(
            mutation(self.repo, "planAllocation", key), AllocationInput(request_id=request_id),
        )

    def approve(self, plan, key=None):
        return self.engine.approve(
            mutation(self.repo, "approveAllocation", key), AllocationApprove(plan_id=plan.plan_id),
        )

    def race(self, a, b):
        ready = Barrier(2)

        def run(plan):
            ready.wait(timeout=10)
            try:
                return self.approve(plan)
            except RuleViolation as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as workers:
            return list(workers.map(run, (a, b)))

    def assert_one_success(self, results):
        self.assertEqual(results.count(409), 1, results)
        self.assertEqual(len(self.repo.snapshot().deliveries), 1)
        return next(result for result in results if result != 409)

    def test_two_thirties_from_fifty_one_wins(self):
        self.load(stocks=(50,), capacities=(40, 40), requests=(30, 30))
        winner = self.assert_one_success(self.race(self.plan(), self.plan("R1")))
        self.assertEqual(winner.deliveries[0].quantity, 30)
        data = self.repo.snapshot()
        c = data.centres[0]
        self.assertEqual((c.physical_stock, c.available_blankets, c.reserved_blankets), (50, 20, 30))
        self.assertEqual(sum(r.committed_quantity for r in data.requests), 30)
        self.assertEqual(sum(s.committed_blankets for s in data.shelters), 30)
        self.assertEqual(sum(v.status == "assigned" for v in data.volunteers), 1)

    def test_two_requests_compete_for_same_demand(self):
        # Imported overlapping requests must still serialize on the shelter row.
        self.load(stocks=(150,), capacities=(50, 50, 50), requests=(50, 30, 30), shared_demand=80)
        self.approve(self.plan())
        s = self.repo.snapshot().shelters[0]
        self.assertEqual((s.required_blankets, s.existing_blankets, s.committed_blankets), (100, 20, 50))
        results = self.race(self.plan("R1"), self.plan("R2"))
        self.assertEqual(results.count(409), 1, results)
        data = self.repo.snapshot()
        self.assertEqual(len(data.deliveries), 2)
        self.assertEqual(data.shelters[0].committed_blankets, 80)
        self.assertEqual(data.shelters[0].unallocated_demand, 0)
        self.assertEqual(data.centres[0].available_blankets, 70)

    def test_simultaneous_request_submissions_share_remaining_demand(self):
        self.load(requests=(50,), shared_demand=80)
        body = RequestCreate(shelter_id="S0", requested_quantity=30, urgency="high", reason="Cold")
        ready = Barrier(2)

        def create(key):
            ready.wait(timeout=10)
            try:
                return mutation(self.repo, "createRequest", key).run(
                    body, ShelterRequest, lambda s: s.create_request(body, self.engine.settings.priority, self.now),
                )
            except RuleViolation as exc:
                return exc.status

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(create, ("first", "second")))
        self.assertEqual(results.count(409), 1, results)
        data = self.repo.snapshot()
        self.assertEqual(sum(r.remaining_quantity for r in data.requests), 80)
        self.assertEqual(data.shelters[0].committed_blankets, 0)

    def test_two_assignments_one_volunteer(self):
        self.load(requests=(30, 30))
        self.assert_one_success(self.race(self.plan(), self.plan("R1")))
        data = self.repo.snapshot()
        self.assertEqual(data.volunteers[0].active_delivery_id, data.deliveries[0].delivery_id)
        self.assertEqual(data.centres[0].reserved_blankets, 30)

    def test_two_plans_cannot_commit_the_same_request_twice(self):
        self.load(stocks=(100,), capacities=(50, 50), shared_demand=100)
        self.assert_one_success(self.race(self.plan(), self.plan()))
        self.assertEqual(self.repo.snapshot().requests[0].committed_quantity, 30)

    def test_concurrent_retries_share_the_same_multi_task_approval(self):
        self.load(stocks=(60, 40), capacities=(60, 40), requests=(100,))
        plan = self.plan()
        ready = Barrier(2)

        def retry(_):
            ready.wait(timeout=10)
            return self.approve(plan, "same-approval")

        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(retry, range(2))
        self.assertEqual(first, second)
        self.assertEqual([d.quantity for d in first.deliveries], [60, 40])
        data = self.repo.snapshot()
        self.assertEqual(len(data.deliveries), 2)
        self.assertEqual(sum(c.reserved_blankets for c in data.centres), 100)

    def test_stale_pair_replans_an_alternative(self):
        self.load(stocks=(30, 30), capacities=(30, 30), requests=(30, 30))
        first, second = self.plan(), self.plan("R1")
        self.assertEqual(first.candidates[0], second.candidates[0].model_copy(update={
            "shelter_id": "S0", "route": first.candidates[0].route,
        }))
        self.approve(first)
        replacement = self.approve(second).deliveries[0]
        self.assertEqual((replacement.centre_id, replacement.volunteer_id), ("C1", "V1"))
        self.assertEqual(sum(c.available_blankets for c in self.repo.snapshot().centres), 0)

    def test_split_preview_approval_and_duplicate(self):
        self.load(stocks=(100, 70, 30), capacities=(120, 80, 50), requests=(200,))
        before = self.repo.snapshot()
        plan = self.plan(key="preview")
        self.assertEqual(plan, self.plan(key="preview"))
        self.assertEqual([c.quantity for c in plan.candidates], [100, 70, 30])
        self.assertEqual(self.repo.snapshot(), before)
        result = self.approve(plan, "approve")
        self.assertEqual(result, self.approve(plan, "approve"))
        self.assertEqual([d.quantity for d in result.deliveries], [100, 70, 30])
        self.assertEqual(result.unallocated_quantity, 0)
        self.assertEqual(len({d.volunteer_id for d in result.deliveries}), 3)
        ids = self.repo.due(self.now + timedelta(hours=1))
        self.assertEqual(len({r.reservation_id for r in ids}), 3)
        self.assertEqual({r.delivery_id for r in ids}, {d.delivery_id for d in result.deliveries})
        with self.assertRaises(RuleViolation) as caught:
            self.approve(plan, "other-key")
        self.assertEqual(caught.exception.status, 409)
        after = self.repo.snapshot()
        self.assertEqual(after.requests[0].status, "allocated")
        self.assertEqual(after.shelters[0].committed_blankets, 200)
        self.assertTrue(all(c.physical_stock == c.reserved_blankets and not c.available_blankets
                            for c in after.centres))

    def test_capacity_and_partial_supply(self):
        self.load(stocks=(75,), capacities=(50, 50), requests=(150,))
        result = self.approve(self.plan())
        self.assertEqual([d.quantity for d in result.deliveries], [50, 25])
        self.assertEqual(result.unallocated_quantity, 75)
        data = self.repo.snapshot()
        self.assertEqual(data.requests[0].status, "partially_allocated")
        self.assertEqual(data.shelters[0].unallocated_demand, 75)
        self.assertEqual(data.centres[0].available_blankets, 0)
        self.assertEqual(self.plan().candidates, [])

    def test_expiry_releases_all_four_resources_exactly_once(self):
        self.load()
        before = self.repo.snapshot()
        result = self.approve(self.plan(), "approval")
        deadline = result.deliveries[0].reservation_expires_at
        self.assertEqual(expire_due(self.repo, deadline - timedelta(seconds=1)), [])
        released = expire_due(self.repo, deadline)
        self.assertEqual(len(released), 1)
        self.assertEqual(expire_due(self.repo, deadline), [])
        self.assertEqual(self.repo.read(Reservation, released[0])[0].status, "expired")
        after = self.repo.snapshot()
        self.assertEqual(after.deliveries[0].status, "expired")
        for field in ("centres", "requests", "shelters", "volunteers"):
            self.assertEqual(getattr(after, field), getattr(before, field))

    def test_expiry_never_restocks_a_task_already_in_transit(self):
        self.load(stocks=(100,), capacities=(60, 40), requests=(100,))
        picked, waiting = self.approve(self.plan()).deliveries

        def simulate_pickup(tx):
            c = tx.get(Centre, picked.centre_id)
            tx.update(c, c.model_copy(update={"reserved_blankets": 40, "physical_stock": 40}))
            task = tx.get(Delivery, picked.delivery_id)
            in_transit = task.model_copy(update={"status": "in_transit"})
            tx.update(task, in_transit)
            return in_transit

        self.repo.execute(ACTOR, "simulatePickup", "sample", "sample", Delivery, simulate_pickup)
        self.assertEqual(len(expire_due(self.repo, waiting.reservation_expires_at)), 1)
        data = self.repo.snapshot()
        centre = data.centres[0]
        self.assertEqual((centre.physical_stock, centre.available_blankets, centre.reserved_blankets), (40, 40, 0))
        self.assertEqual(data.requests[0].committed_quantity, 60)
        self.assertEqual(data.volunteers[0].active_delivery_id, picked.delivery_id)

    def test_expired_preview(self):
        self.load()
        plan = self.plan()
        self.now = plan.expires_at
        with self.assertRaises(RuleViolation) as caught:
            self.approve(plan)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(len(self.repo.snapshot().deliveries), 0)
