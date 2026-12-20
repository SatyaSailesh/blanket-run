"""Transactional invariants shared by SQLite and DynamoDB."""

from datetime import datetime, timedelta
from uuid import uuid4

from .contracts.blanket_run import (
    AllocationCandidate, AllocationPlan, Centre, Delivery, Shelter, ShelterRequest, Volunteer,
)
from .matching import available, eligible, journey_inputs, remaining
from .records import Reservation
from .repositories import RuleViolation, Transaction, WritableRepository
from .route_retention import valid_at
from .security import Principal


class StaleCandidate(RuleViolation):
    def __init__(self):
        super().__init__(409, "Supply, demand or assignment changed. Refresh the plan.")


class IneligibleExpiry(RuleViolation):
    def __init__(self):
        super().__init__(409, "Reservation no longer eligible for release")


def _adjust(tx: Transaction, centre: Centre, shelter: Shelter, request: ShelterRequest,
            volunteer: Volunteer, delivery_id: str, amount: int, *, unavailable: bool = False) -> None:
    """Positive deltas reserve. Negative deltas release before pickup only."""
    committed = request.committed_quantity + amount
    left = request.remaining_quantity - amount
    status = "partially_allocated" if committed or request.delivered_quantity else "pending_allocation"
    if not left:
        status = "allocated"
    tx.update(centre, centre.model_copy(update={
        "available_blankets": centre.available_blankets - amount,
        "reserved_blankets": centre.reserved_blankets + amount,
    }))
    tx.update(shelter, shelter.model_copy(update={
        "committed_blankets": shelter.committed_blankets + amount,
        "unallocated_demand": shelter.unallocated_demand - amount,
    }))
    tx.update(request, request.model_copy(update={
        "committed_quantity": committed, "remaining_quantity": left, "status": status,
    }))
    tx.update(volunteer, volunteer.model_copy(update={
        "active_delivery_id": delivery_id if amount > 0 else "",
        "status": "assigned" if amount > 0 else ("unavailable" if unavailable else "available"),
    }))


def reserve(tx: Transaction, plan_id: str, owner: str, step: int, candidate: AllocationCandidate,
            inputs: list, now: datetime, lifetime: int) -> Delivery:
    plan = tx.get(AllocationPlan, plan_id)
    state = tx.details(AllocationPlan, plan_id)
    if plan.expires_at <= now:
        raise RuleViolation(409, "Preview expired. Generate a fresh plan.")
    if candidate.route.source != "simulated" and (
        not candidate.route.geometry or not valid_at(candidate.route.calculated_at, now)
    ):
        raise RuleViolation(409, "Road estimate expired. Generate a fresh plan.")
    if state.get("closed") or state.get("owner", owner) != owner or state.get("step", 0) != step:
        raise RuleViolation(409, "Plan already approved or in progress")
    c = tx.get(Centre, candidate.centre_id)
    s = tx.get(Shelter, candidate.shelter_id)
    r = tx.get(ShelterRequest, plan.request_id)
    v = tx.get(Volunteer, candidate.volunteer_id)
    qty = candidate.quantity
    if (not available(c) or not eligible(v) or inputs != journey_inputs(v, c, s)
            or qty > min(c.available_blankets, remaining(r, s), v.capacity_blankets, state["budget"])):
        raise StaleCandidate()

    delivery_id = "DEL-" + uuid4().hex
    reservation = Reservation(
        reservation_id="RES-" + uuid4().hex, plan_id=plan_id, delivery_id=delivery_id,
        request_id=r.request_id, centre_id=c.centre_id, shelter_id=s.shelter_id,
        volunteer_id=v.volunteer_id, quantity=qty, status="active",
        expires_at=now + timedelta(seconds=lifetime),
    )
    delivery = Delivery(
        delivery_id=delivery_id, request_id=r.request_id, centre_id=c.centre_id,
        shelter_id=s.shelter_id, volunteer_id=v.volunteer_id, quantity=qty,
        received_quantity=0, status="pending_acceptance", route=candidate.route,
        position=v.location, tracking_mode="simulated",
        reservation_expires_at=reservation.expires_at, updated_at=now,
    )
    _adjust(tx, c, s, r, v, delivery_id, qty)
    tx.insert(reservation)
    tx.insert(delivery, {"reservation_id": reservation.reservation_id})
    state.update(owner=owner, step=step + 1, budget=state["budget"] - qty)
    tx.update(plan, plan, state)
    return delivery


def release_expired(tx: Transaction, identity: str, now: datetime) -> Reservation:
    hold = tx.get(Reservation, identity)
    task = tx.get(Delivery, hold.delivery_id)
    if (hold.status != "active" or hold.expires_at > now
            or task.status not in {"pending_acceptance", "reserved", "en_route_pickup"}):
        raise IneligibleExpiry()
    release_stock(tx, hold, task)
    expired = hold.model_copy(update={"status": "expired"})
    tx.update(hold, expired)
    tx.update(task, task.model_copy(update={"status": "expired", "updated_at": now}))
    return expired


def release_stock(tx: Transaction, hold: Reservation, task: Delivery, *, unavailable=False) -> None:
    c = tx.get(Centre, hold.centre_id)
    s = tx.get(Shelter, hold.shelter_id)
    r = tx.get(ShelterRequest, hold.request_id)
    v = tx.get(Volunteer, hold.volunteer_id)
    details = tx.details(Delivery, task.delivery_id)
    if (hold.status != "active" or task.delivery_id != hold.delivery_id
            or task.status not in {"pending_acceptance", "reserved", "en_route_pickup"}
            or task.reservation_expires_at != hold.expires_at
            or details.get("reservation_id") != hold.reservation_id
            or details.get("custodian") or task.received_quantity
            or task.volunteer_id != v.volunteer_id or v.active_delivery_id != task.delivery_id
            or task.centre_id != c.centre_id or task.shelter_id != s.shelter_id
            or task.request_id != r.request_id or r.shelter_id != s.shelter_id
            or task.quantity != hold.quantity or v.status != "assigned"
            or c.physical_stock != c.available_blankets + c.reserved_blankets
            or hold.quantity > min(c.reserved_blankets, s.committed_blankets, r.committed_quantity)):
        raise RuleViolation(409, "Reservation no longer eligible for release")
    _adjust(tx, c, s, r, v, task.delivery_id, -hold.quantity, unavailable=unavailable)


def expire_due(repository: WritableRepository, now: datetime) -> list[str]:
    """Run from a scheduler or local CLI. Never depend on TTL deletion."""
    actor = Principal(sub="reservation-expiry", role="admin")
    released = []
    for hold in repository.due(now):
        rid = hold.reservation_id
        try:
            repository.execute(actor, "expireReservation", rid, rid, Reservation,
                               lambda tx: release_expired(tx, rid, now))
        except IneligibleExpiry:
            # A concurrent pickup or release must not block other due holds.
            continue
        except RuleViolation as exc:
            # A DynamoDB read can straddle the winning pickup transaction.
            # Suppress only a confirmed terminal race, never a broken active hold.
            if exc.status != 409 or repository.read(Reservation, rid)[0].status == "active":
                raise
        else:
            released.append(rid)
    return released
