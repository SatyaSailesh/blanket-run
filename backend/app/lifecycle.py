"""Delivery commands. All custody and inventory writes share one transaction."""

from collections.abc import Callable
from datetime import datetime

from .contracts.blanket_run import (
    Cancel, Centre, Completion, ContractModel, Delivery, Emergency, Handover, LocationUpdate,
    Pickup, Shelter, ShelterRequest, Volunteer,
)
from .management import Mutation
from .records import Reservation
from .recovery import Backup, find_backup, progress, validate_backup
from .repositories import read_view, RuleViolation, Transaction
from .reservations import release_stock
from .routing import RoutingProvider
from .rules import demand
from .security import Principal
from .verification import verify

PRE_PICKUP = {"pending_acceptance", "reserved", "en_route_pickup"}
ALLOWED = {
    "claimDelivery": {"pending_acceptance"},
    "startPickupJourney": {"reserved"},
    "confirmPickup": {"en_route_pickup"},
    "updateLocation": {"en_route_pickup", "in_transit"},
    "cancelDelivery": PRE_PICKUP,
    "reportEmergency": PRE_PICKUP | {"in_transit"},
    "confirmHandover": {"handover_pending"},
    "completeDelivery": {"in_transit"},
}
ROLES = {
    "claimDelivery": ("volunteer",),
    "startPickupJourney": ("volunteer",),
    "confirmPickup": ("centre", "admin"),
    "updateLocation": ("volunteer",),
    "cancelDelivery": ("admin", "volunteer"),
    "reportEmergency": ("volunteer", "admin"),
    "confirmHandover": ("admin",),
    "completeDelivery": ("shelter", "admin"),
}


class Outcome(ContractModel):
    # A bad code counts as one durable attempt, including on client retries.
    delivery: Delivery | None = None


def authorize(actor: Principal, task: Delivery, operation: str) -> None:
    if actor.role not in ROLES[operation]:
        raise RuleViolation(403, "Role cannot perform this action")
    owners = {"volunteer": task.volunteer_id, "centre": task.centre_id, "shelter": task.shelter_id}
    if actor.role != "admin" and (actor.role not in owners or actor.entity_id != owners[actor.role]):
        raise RuleViolation(403, "Outside your delivery scope")
    if task.status not in ALLOWED[operation]:
        raise RuleViolation(409, "Action unavailable in the current delivery state")


class Transition:
    def __init__(self, tx: Transaction, task: Delivery, now: datetime):
        self.tx, self.task, self.now = tx, task, now
        self.details = tx.details(Delivery, task.delivery_id)
        if not self.details.get("reservation_id"):
            raise RuleViolation(409, "Missing reservation link")
        self.hold = tx.get(Reservation, self.details["reservation_id"])
        self.volunteer = tx.get(Volunteer, task.volunteer_id)
        v, hold = self.volunteer, self.hold
        if (v.status != "assigned" or v.active_delivery_id != task.delivery_id
                or v.verification_status != "approved" or v.capacity_blankets < task.quantity
                or any(getattr(hold, field) != getattr(task, field) for field in (
                    "delivery_id", "centre_id", "shelter_id", "request_id", "volunteer_id", "quantity"))
                or hold.expires_at != task.reservation_expires_at or task.received_quantity):
            raise RuleViolation(409, "Assignment or reservation requires reconciliation")
        if task.status in PRE_PICKUP:
            if hold.status != "active" or now >= hold.expires_at or self.details.get("custodian"):
                raise RuleViolation(409, "An active unexpired reservation is required")
        elif hold.status != "picked_up" or self.details.get("custodian") != task.volunteer_id:
            raise RuleViolation(409, "Physical custody requires reconciliation")

    def save(self, status: str, **fields) -> Outcome:
        result = self.task.model_copy(update=dict(fields, status=status, updated_at=self.now))
        # Never retain a projection derived from restricted road geometry.
        self.details.pop("progress_percent", None)
        if result.route.source == "simulated":
            self.details["progress_percent"] = (
                100.0 if status == "delivered" else progress(result.route, result.position)
            )
        self.tx.update(self.task, result, self.details)
        return Outcome(delivery=result)

    def release(self, emergency=False) -> Outcome:
        release_stock(self.tx, self.hold, self.task, unavailable=emergency)
        self.tx.update(self.hold, self.hold.model_copy(update={"status": "cancelled"}))
        return self.save("cancelled")

    def pickup(self, body: Pickup) -> Outcome:
        c = self.tx.get(Centre, self.task.centre_id)
        q = self.task.quantity
        if (body.quantity != q or c.status != "active" or c.reserved_blankets < q
                or c.physical_stock != c.available_blankets + c.reserved_blankets):
            raise RuleViolation(409, "Exact reserved quantity at an active centre required")
        self.tx.update(c, c.model_copy(update={
            "physical_stock": c.physical_stock - q, "reserved_blankets": c.reserved_blankets - q,
        }))
        self.tx.update(self.hold, self.hold.model_copy(update={"status": "picked_up"}))
        self.details["custodian"] = self.volunteer.volunteer_id
        self.tx.update(self.volunteer, self.volunteer.model_copy(update={"location": c.location}))
        return self.save("in_transit", position=c.location, tracking_mode="simulated")

    def location(self, body: LocationUpdate) -> Outcome:
        self.tx.update(self.volunteer, self.volunteer.model_copy(update={"location": body.position}))
        return self.save(self.task.status, position=body.position, tracking_mode=body.tracking_mode)

    def transfer(self, backup: Backup, meeting=None, handover: Handover | None = None) -> Outcome:
        new = self.tx.get(Volunteer, backup.volunteer_id)
        centre = self.tx.get(Centre, self.task.centre_id)
        shelter = self.tx.get(Shelter, self.task.shelter_id)
        validate_backup(backup, new, self.task, centre, shelter, meeting)
        if handover:
            if not verify(self.tx, self.task, self.now, handover.confirmation_code, new.volunteer_id):
                return Outcome()
            self.details["custodian"] = new.volunteer_id
            self.details.pop("suggested_backup", None)
        old = self.volunteer
        self.tx.update(old, old.model_copy(update={
            "status": "unavailable", "active_delivery_id": "",
        }))
        self.tx.update(new, new.model_copy(update={
            "status": "assigned", "active_delivery_id": self.task.delivery_id,
            "location": meeting or new.location,
        }))
        self.tx.update(self.hold, self.hold.model_copy(update={"volunteer_id": new.volunteer_id}))
        return self.save("in_transit" if handover else "pending_acceptance",
                         volunteer_id=new.volunteer_id, position=meeting or new.location,
                         route=backup.route, tracking_mode="simulated")

    def emergency(self, body: Emergency, backup: Backup | None) -> Outcome:
        self.details.update(emergency_reason=body.reason, emergency_note=body.note,
                            emergency_position=body.position.model_dump())
        if self.task.status in PRE_PICKUP:
            return self.transfer(backup) if backup else self.release(emergency=True)
        # No transfer or new hold until an administrator confirms physical handover.
        self.details["suggested_backup"] = backup.volunteer_id if backup else ""
        self.tx.update(self.volunteer, self.volunteer.model_copy(update={"location": body.position}))
        return self.save("handover_pending", position=body.position, tracking_mode="simulated")

    def complete(self, body: Completion) -> Outcome:
        q = self.task.quantity
        if body.received_quantity != q:
            raise RuleViolation(409, "Exact receipt required. Refer discrepancies to an administrator.")
        s = self.tx.get(Shelter, self.task.shelter_id)
        r = self.tx.get(ShelterRequest, self.task.request_id)
        if (r.shelter_id != s.shelter_id or min(s.committed_blankets, r.committed_quantity) < q
                or r.status not in {"allocated", "partially_allocated"}
                or r.requested_quantity != r.committed_quantity + r.delivered_quantity + r.remaining_quantity
                or s.unallocated_demand != demand(s.required_blankets, s.existing_blankets, s.committed_blankets)):
            raise RuleViolation(409, "Committed quantities require reconciliation")
        if not verify(self.tx, self.task, self.now, body.confirmation_code):
            return Outcome()
        existing, incoming = s.existing_blankets + q, s.committed_blankets - q
        self.tx.update(s, s.model_copy(update={
            "existing_blankets": existing, "committed_blankets": incoming,
            "unallocated_demand": demand(s.required_blankets, existing, incoming),
        }))
        received = r.delivered_quantity + q
        self.tx.update(r, r.model_copy(update={
            "committed_quantity": r.committed_quantity - q, "delivered_quantity": received,
            "status": "fulfilled" if received == r.requested_quantity else r.status,
        }))
        self.tx.update(self.volunteer, self.volunteer.model_copy(update={
            "active_delivery_id": "", "status": "available", "location": s.location,
        }))
        self.tx.update(self.hold, self.hold.model_copy(update={"status": "delivered"}))
        self.details["custodian"] = ""
        return self.save("delivered", received_quantity=q, position=s.location, tracking_mode="simulated")


def execute_delivery(write: Mutation, identity: str, body: ContractModel | None,
                     routes: RoutingProvider, clock: Callable[[], datetime]) -> Delivery:
    repo, op = write.repository, write.operation
    scope = (write.actor, op, write.key, write.fingerprint(body), Outcome)
    previous = repo.replay(*scope)
    backup = None
    planned_for = None
    if previous is None and isinstance(body, (Emergency, Handover)):
        # Provider calls must never hold a transaction open. Recheck the same
        # custody, meeting point and candidate inputs inside the transaction.
        planned_for, _ = repo.read(Delivery, identity)
        try:
            authorize(write.actor, planned_for, op)
            handover = isinstance(body, Handover)
            if handover and (body.quantity != planned_for.quantity or not body.backup_volunteer_id.strip()):
                raise RuleViolation(409, "Verify the backup and full handover quantity")
            meeting = planned_for.position if handover else (
                body.position if planned_for.status == "in_transit" else None
            )
            data = read_view(repo, "recovery")
            try:
                backup = find_backup(data, planned_for, routes, meeting,
                                     body.backup_volunteer_id if handover else None)
            except RuleViolation as exc:
                # A provider outage cannot prevent an emergency report.
                if exc.status != 503 or handover:
                    raise
        except RuleViolation:
            previous = repo.replay(*scope)
            if previous is None:
                raise

    def change(tx: Transaction) -> Outcome:
        task = tx.get(Delivery, identity)
        authorize(write.actor, task, op)
        if planned_for and planned_for != task:
            raise RuleViolation(409, "Delivery changed while selecting a backup")
        action = Transition(tx, task, clock())
        if op == "claimDelivery":
            return action.save("reserved")
        if op == "startPickupJourney":
            return action.save("en_route_pickup")
        if isinstance(body, Pickup):
            return action.pickup(body)
        if isinstance(body, LocationUpdate):
            return action.location(body)
        if isinstance(body, Cancel):
            if not body.reason.strip():
                raise RuleViolation(422, "Cancellation reason required")
            action.details["cancellation_reason"] = body.reason.strip()
            return action.release()
        if isinstance(body, Emergency):
            return action.emergency(body, backup)
        if isinstance(body, Handover):
            if not backup:
                raise RuleViolation(409, "No eligible reachable backup for this handover")
            return action.transfer(backup, task.position, body)
        if isinstance(body, Completion):
            return action.complete(body)
        raise RuleViolation(400, "Unknown delivery command")

    outcome = previous or repo.execute(*scope, change)
    if outcome.delivery is None:
        raise RuleViolation(409, "Verification failed")
    return outcome.delivery
