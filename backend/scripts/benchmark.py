"""Local dispatch experiments. Every run uses a new SQLite file and simulated journeys."""

import hashlib
import json
import tempfile
from datetime import timedelta
from functools import partial
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from backend.app.allocation import Allocator
from backend.app.config import Settings
from backend.app.contracts.blanket_run import (
    AllocationApprove, AllocationCandidate, AllocationInput, Centre, Completion, Emergency,
    Handover, Pickup, Shelter, ShelterRequest, Volunteer,
)
from backend.app.dashboard import build_dashboard
from backend.app.lifecycle import execute_delivery
from backend.app.management import Mutation
from backend.app.matching import eligible, journey_inputs, propose
from backend.app.priority import assess
from backend.app.repositories import RuleViolation
from backend.app.routing import SimulatedRouting, distance
from backend.app.security import Principal
from backend.app.seed_data import check
from backend.app.sqlite_repository import SQLiteRepository
from backend.app.verification import issue_demo_code
from backend.scripts.generate_dataset import generate

ADMIN = Principal(sub="benchmark", role="admin")


class FrozenJourneys:
    def __init__(self, seed, now):
        targets = {r.shelter_id for r in seed.requests if r.remaining_quantity}
        provider = SimulatedRouting()
        self.routes = {
            (v.volunteer_id, c.centre_id, s.shelter_id):
                provider.route(v, c, s).model_copy(update={"calculated_at": now})
            for v in seed.volunteers if eligible(v)
            for c in seed.centres for s in seed.shelters if s.shelter_id in targets
        }

    def route(self, volunteer, centre, shelter):
        return self.routes[volunteer.volunteer_id, centre.centre_id, shelter.shelter_id]


def nearest(centres, volunteers, shelter, stock, limit, routes):
    # Same eligibility and quantity rules. Take the closest centre first, then
    # its closest eligible volunteer, without optimizing the combined journey.
    for c in centres:
        nearby = sorted(volunteers, key=lambda v: (distance(v.location, c.location), v.volunteer_id))
        for v in nearby:
            route = routes.route(v, c, shelter)
            if route is not None:
                return AllocationCandidate(
                    centre_id=c.centre_id, shelter_id=shelter.shelter_id,
                    volunteer_id=v.volunteer_id, route=route,
                    quantity=min(limit, stock[c.centre_id], v.capacity_blankets),
                ), journey_inputs(v, c, shelter)


def configure_wave(repo, seed, cold):
    repo.initialize(lambda: seed)
    if not cold:
        return

    def stress(tx):
        available = [v.volunteer_id for v in seed.volunteers if eligible(v)][:5]
        for v in tx.list(Volunteer):
            if eligible(v) and v.volunteer_id not in available:
                tx.update(v, v.model_copy(update={"status": "unavailable"}))
        for s in tx.list(Shelter):
            forecast = s.weather.model_copy(update={"forecast_min_c": -5.0})
            tx.update(s, s.model_copy(update={"weather": forecast}))
        for r in tx.list(ShelterRequest):
            if r.remaining_quantity:
                tx.update(r, r, {"urgency": "high", "reason": "Simulated cold wave"})
        return tx.get(Centre, seed.centres[0].centre_id)

    repo.execute(ADMIN, "benchmarkScenario", "cold", "cold", Centre, stress)


def order(data, scores, priority):
    return sorted((r for r in data.requests if r.request_id in scores), key=lambda r: (
        -scores[r.request_id].score if priority else 0, r.created_at, r.request_id,
    ))


def mutation(repo, operation, actor=ADMIN, identity=None):
    return Mutation(repo, actor, operation, uuid4().hex, {"id": identity} if identity else {})


def scoped(role, identity):
    return Principal(sub=f"bench-{role}-{identity}", role=role, entity_id=identity)


def confirm(repo, task, now, *, breakdown=False):
    def submit(operation, actor, body=None):
        return execute_delivery(mutation(repo, operation, actor, task.delivery_id), task.delivery_id,
                                body, SimulatedRouting(), lambda: now)

    driver = scoped("volunteer", task.volunteer_id)
    shelter = scoped("shelter", task.shelter_id)
    submit("claimDelivery", driver)
    submit("startPickupJourney", driver)
    picked = submit("confirmPickup", scoped("centre", task.centre_id), Pickup(quantity=task.quantity))
    if breakdown:
        pending = submit("reportEmergency", driver, Emergency(
            reason="vehicle_breakdown", position=picked.position, note="Simulated recovery drill",
        ))
        backup = repo.read(type(task), pending.delivery_id)[1]["suggested_backup"]
        if not backup:
            return pending
        code = issue_demo_code(repo, driver, task.delivery_id, now, backup_id=backup)
        submit("confirmHandover", ADMIN, Handover(
            confirmation_code=code, backup_volunteer_id=backup, quantity=task.quantity,
        ))
    token = issue_demo_code(repo, shelter, task.delivery_id, now)
    return submit("completeDelivery", shelter, Completion(
        received_quantity=task.quantity, confirmation_code=token,
    ))


def reconcile(data, supplied):
    dashboard = build_dashboard(data)
    check(all(c.physical_stock == c.available_blankets + c.reserved_blankets and
              min(c.reserved_blankets, c.available_blankets) >= 0 for c in data.centres),
          "Centre ledger mismatch")
    physical = sum(c.physical_stock for c in data.centres)
    error = physical + dashboard.in_transit_blankets + dashboard.delivered_blankets - supplied
    check(error == 0, "Global ledger mismatch")
    for s in data.shelters:
        requests = [r for r in data.requests if r.shelter_id == s.shelter_id]
        check(sum(r.committed_quantity for r in requests) == s.committed_blankets,
              "Outstanding commitments mismatch")
        check(s.unallocated_demand == max(0, s.required_blankets - s.existing_blankets - s.committed_blankets),
              "Shelter ledger mismatch")
    return error


def experiment(repo, seed, routes, now, cold, priority, journey):
    configure_wave(repo, seed, cold)
    data = repo.snapshot()
    digest = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    settings = Settings()
    scores = assess(data.shelters, data.requests, data.urgencies, now, settings.priority)
    queued = order(data, scores, priority)
    critical = {r.request_id for r in queued if scores[r.request_id].level == "high"}
    demand = sum(r.remaining_quantity for r in queued if r.request_id in critical)
    planner = propose if journey else partial(propose, choose=nearest)
    engine = Allocator(settings, routes, lambda: now, planner=planner)
    tasks, inputs = [], []
    prevented = 0
    supplied = seed.summary()["verified_blankets"]
    start = perf_counter()
    for request in queued:
        inputs.append(repo.snapshot())
        body = AllocationInput(request_id=request.request_id)
        plan = engine.preview(mutation(repo, "planAllocation"), body)
        if not plan.candidates:
            continue
        rival = engine.preview(mutation(repo, "planAllocation"), body)
        result = engine.approve(mutation(repo, "approveAllocation"), AllocationApprove(plan_id=plan.plan_id))
        tasks.extend(result.deliveries)
        if result.unallocated_quantity == 0:
            try:
                engine.approve(mutation(repo, "approveAllocation"), AllocationApprove(plan_id=rival.plan_id))
            except RuleViolation as exc:
                if exc.status != 409:
                    raise
                prevented += 1
            else:
                raise AssertionError("Duplicate allocation succeeded")
    check(len({d.volunteer_id for d in tasks}) == len(tasks), "Volunteer reused within one wave")
    reconcile(repo.snapshot(), supplied)
    receipts = [confirm(repo, task, now) for task in tasks]
    final = repo.snapshot()
    error = reconcile(final, supplied)
    elapsed = perf_counter() - start
    # Reuse the exact snapshots for compute-only timing, excluding I/O and setup.
    samples = []
    for _ in range(7):
        start = perf_counter()
        ranked = assess(data.shelters, data.requests, data.urgencies, now, settings.priority) if priority else scores
        for snapshot, request in zip(inputs, order(data, ranked, priority), strict=True):
            planner(snapshot, request.request_id, routes)
        samples.append(1000 * (perf_counter() - start))
    delivered = sum(d.received_quantity for d in receipts)
    high = sum(d.received_quantity for d in receipts if d.request_id in critical)
    check(sum(d.received_quantity for d in final.deliveries) == seed.summary()["delivered_blankets"] + delivered,
          "Confirmed delivery totals mismatch")
    check(sum(s.existing_blankets for s in final.shelters) - sum(s.existing_blankets for s in data.shelters)
          == delivered, "Confirmed shelter inventory mismatch")
    return {
        "input_sha256": digest, "order": "priority" if priority else "fcfs",
        "selection": "journey" if journey else "nearest", "confirmed_blankets": delivered,
        "requested": sum(r.remaining_quantity for r in queued), "critical_confirmed": high,
        "critical_requested": demand, "critical_percent": round(100 * high / demand, 2) if demand else None,
        "critical_shelters": len(critical), "critical_shelters_fully_served": sum(
            r.request_id in critical and r.status == "fulfilled" for r in final.requests),
        "inventory_error_blankets": error, "reconciled_centres": len(final.centres),
        "stale_approvals_rejected": prevented, "tasks": len(tasks),
        "km_per_blanket": round(sum(d.route.distance_km for d in receipts) / delivered, 4) if delivered else None,
        "minutes_per_blanket": round(sum(d.route.duration_minutes for d in receipts) / delivered, 4) if delivered else None,
        "median_planning_ms": round(median(samples), 3), "workflow_ms": round(1000 * elapsed, 2),
    }


def run():
    seed = generate()
    now = max(r.created_at for r in seed.requests) + timedelta(hours=48)
    routes = FrozenJourneys(seed, now)
    output = {"seed": seed.seed, "as_of": now.isoformat(), "policy": "v1",
              "route_matrix": "simulated two-leg at 25 km/h", "matrix_entries": len(routes.routes)}
    with tempfile.TemporaryDirectory() as folder:
        for cold, name in ((False, "seeded"), (True, "cold_wave_five_drivers")):
            results = []
            for priority in (False, True):
                for journey in (False, True):
                    repo = SQLiteRepository(Path(folder, f"{name}-{priority}-{journey}.sqlite3"))
                    results.append(experiment(repo, seed, routes, now, cold, priority, journey))
            check(len({r["input_sha256"] for r in results}) == 1, "Policies received different inputs")
            output[name] = results
        # Independent safety exercises. Never contaminate either policy's metrics.
        drills = []
        for no_backup in (False, True):
            repo = SQLiteRepository(Path(folder, f"breakdown-{no_backup}.sqlite3"))
            repo.initialize(lambda: seed)
            if no_backup:
                def restrict(tx):
                    for v in tx.list(Volunteer):
                        if v.volunteer_id != "V002":
                            tx.update(v, v.model_copy(update={"status": "unavailable"}))
                    return tx.get(Volunteer, "V002")
                repo.execute(ADMIN, "exercise", "one", "one", Volunteer, restrict)
            engine = Allocator(Settings(), routes, lambda: now)
            plan = engine.preview(mutation(repo, "planAllocation"), AllocationInput(request_id="OPEN-S005"))
            task, = engine.approve(mutation(repo, "approveAllocation"), AllocationApprove(plan_id=plan.plan_id)).deliveries
            drills.append(confirm(repo, task, now, breakdown=True).status)
            reconcile(repo.snapshot(), seed.summary()["verified_blankets"])
        output["separate_breakdown_drills"] = {"recovered": drills.count("delivered"),
                                                "stranded": drills.count("handover_pending")}
        # Deliberately unsafe arithmetic only. Both readers observe the same 50.
        output["unsafe_simulation_shortfall"] = max(0, sum(q for q in (30, 30) if q <= 50) - 50)
    return output


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
