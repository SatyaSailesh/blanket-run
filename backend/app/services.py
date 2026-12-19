"""Phase 2 rules. Each method runs inside one repository transaction."""

import re
from datetime import datetime, timezone
from uuid import uuid4

from .contracts.blanket_run import (
    Application, Approval, Availability, Centre, CentreCreate, Donation, DonationCreate,
    DonationVerify, RequestCreate, Shelter, ShelterCreate, ShelterRequest, Volunteer,
    VolunteerApply,
)
from .repositories import RuleViolation, Transaction
from .priority import PriorityPolicy, score
from .rules import contact_key, demand, population_valid, unavailable_weather, unscored, valid_capacity
from .security import Principal
from .config import WeatherPolicy
from .weather import as_of


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex}"


def _required(*values: str) -> None:
    if not all(value.strip() for value in values):
        raise RuleViolation(422, "Required text fields cannot be blank")


def _facility(body: CentreCreate | ShelterCreate) -> None:
    _required(body.name, body.contact_name, contact_key(body.contact_number), body.address)


def _can_transport(vehicle: str, capacity: int, available: bool) -> None:
    if not valid_capacity(vehicle, capacity) or (available and capacity == 0):
        raise RuleViolation(422, "Vehicle, availability and blanket capacity must agree")


class Services:
    def __init__(self, tx: Transaction, user: Principal):
        self.tx = tx
        self.user = user

    def _owner(self, identity: str) -> None:
        if self.user.role != "admin" and self.user.entity_id != identity:
            raise RuleViolation(403, "Outside your account scope")

    def create_centre(self, body: CentreCreate) -> Centre:
        _facility(body)
        centre = Centre(
            **body.model_dump(exclude={"initial_stock"}), centre_id=_id("C"),
            physical_stock=body.initial_stock, available_blankets=body.initial_stock,
            reserved_blankets=0, status="active",
        )
        self.tx.insert(centre)
        return centre

    def create_shelter(self, body: ShelterCreate) -> Shelter:
        _facility(body)
        if not population_valid(body.population):
            raise RuleViolation(422, "Age groups must add up to the population total")
        admin = self.user.role == "admin"
        shelter = Shelter(
            **body.model_dump(), shelter_id=_id("S") if admin else self.user.entity_id,
            committed_blankets=0, unallocated_demand=demand(body.required_blankets, body.existing_blankets),
            status="active" if admin else "pending_verification",
            weather=unavailable_weather(datetime.now(timezone.utc)), priority=unscored(),
        )
        self.tx.insert(shelter, {"owner": self.user.sub})
        return shelter

    def apply(self, body: VolunteerApply) -> Application:
        _required(body.name, contact_key(body.contact_number), body.address)
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", body.email):
            raise RuleViolation(422, "Invalid email")
        _can_transport(body.vehicle_type, body.capacity_blankets, body.available)
        documents = [body.verification_document_id]
        if body.vehicle_type != "none" or body.license_document_id:
            documents.append(body.license_document_id)
        if not all(re.fullmatch(r"DEMO-[A-Za-z0-9_-]+", ref) for ref in documents):
            raise RuleViolation(422, "Use fictional DEMO- document references only")
        volunteer_id = self.user.entity_id if self.user.role == "volunteer" else _id("V")
        if self.user.role == "volunteer":
            if any(v.volunteer_id == volunteer_id for v in self.tx.list(Volunteer)):
                raise RuleViolation(409, "Volunteer already registered")
            for pending in self.tx.list(Application):
                if pending.status == "pending_verification":
                    details = self.tx.details(Application, pending.application_id)
                    if details["volunteer_id"] == volunteer_id:
                        raise RuleViolation(409, "Application already pending")
        application = Application(application_id=_id("APP"), status="pending_verification")
        self.tx.insert(application, {
            "owner": self.user.sub, "volunteer_id": volunteer_id, "profile": body.model_dump(),
        })
        return application

    def review(self, identity: str, body: Approval) -> Application:
        application = self.tx.get(Application, identity)
        if application.status != "pending_verification":
            raise RuleViolation(409, "Application already reviewed")
        details = self.tx.details(Application, identity)
        details["review_reason"] = body.reason
        result = Application(
            application_id=identity, status="approved" if body.approved else "rejected",
        )
        # Releasing the pending contact and claiming it for the volunteer are atomic.
        self.tx.update(application, result, details)
        if body.approved:
            profile = VolunteerApply.model_validate(details["profile"])
            volunteer = Volunteer(
                volunteer_id=details["volunteer_id"], name=profile.name,
                contact_number=profile.contact_number, location=profile.location,
                vehicle_type=profile.vehicle_type, capacity_blankets=profile.capacity_blankets,
                status="available" if profile.available else "unavailable",
                active_delivery_id="", verification_status="approved",
            )
            self.tx.insert(volunteer, {"owner": details["owner"], "application_id": identity})
        return result

    def availability(self, identity: str, body: Availability) -> Volunteer:
        self._owner(identity)
        volunteer = self.tx.get(Volunteer, identity)
        if volunteer.verification_status != "approved":
            raise RuleViolation(403, "Volunteer approval required")
        if volunteer.active_delivery_id or volunteer.status == "assigned":
            raise RuleViolation(409, "Cannot change availability during an assignment")
        _can_transport(volunteer.vehicle_type, volunteer.capacity_blankets, body.available)
        result = volunteer.model_copy(update={
            "status": "available" if body.available else "unavailable", "location": body.location,
        })
        self.tx.update(volunteer, result)
        return result

    def _active_centre(self, identity: str) -> Centre:
        if self.user.role == "centre":
            self._owner(identity)
        centre = self.tx.get(Centre, identity)
        if centre.status != "active":
            raise RuleViolation(409, "Centre is inactive")
        return centre

    def donate(self, body: DonationCreate) -> Donation:
        self._active_centre(body.centre_id)
        _required(body.donor_name)
        donation = Donation(
            **body.model_dump(), donation_id=_id("DON"), status="pending",
            created_at=datetime.now(timezone.utc),
        )
        self.tx.insert(donation, {"owner": self.user.sub, "accepted_quantity": 0})
        return donation

    def verify(self, identity: str, body: DonationVerify) -> Donation:
        donation = self.tx.get(Donation, identity)
        centre = self._active_centre(donation.centre_id)
        if donation.status != "pending":
            raise RuleViolation(409, "Donation already reviewed")
        qty = body.accepted_quantity
        if qty > donation.quantity:
            raise RuleViolation(422, "Receipt cannot exceed the registered quantity")
        if centre.physical_stock != centre.available_blankets + centre.reserved_blankets:
            raise RuleViolation(409, "Centre inventory requires reconciliation")
        if qty:
            self.tx.update(centre, centre.model_copy(update={
                "physical_stock": centre.physical_stock + qty,
                "available_blankets": centre.available_blankets + qty,
            }))
        result = donation.model_copy(update={"status": "verified" if qty else "rejected"})
        details = self.tx.details(Donation, identity)
        details["accepted_quantity"] = qty
        self.tx.update(donation, result, details)
        return result

    def create_request(self, body: RequestCreate, policy: PriorityPolicy, now: datetime,
                       weather_policy: WeatherPolicy = WeatherPolicy()) -> ShelterRequest:
        self._owner(body.shelter_id)
        _required(body.reason)
        shelter = self.tx.get(Shelter, body.shelter_id)
        if shelter.status != "active":
            raise RuleViolation(409, "Requests require an active shelter")
        outstanding = demand(
            shelter.required_blankets, shelter.existing_blankets, shelter.committed_blankets,
        )
        # Open requests already cover part of the uncommitted demand. They do not
        # become incoming commitments or change inventory at submission time.
        open_quantity = sum(
            r.remaining_quantity for r in self.tx.list(ShelterRequest)
            if r.shelter_id == body.shelter_id and r.status in {"pending_allocation", "partially_allocated"}
        )
        if body.requested_quantity > outstanding - open_quantity:
            raise RuleViolation(409, "Requested quantity exceeds remaining unrequested demand")
        request = ShelterRequest(
            request_id=_id("REQ"), shelter_id=body.shelter_id,
            requested_quantity=body.requested_quantity, remaining_quantity=body.requested_quantity,
            committed_quantity=0, delivered_quantity=0, status="pending_allocation",
            created_at=now, priority=unscored(),
        )
        current = shelter.model_copy(update={"weather": as_of(shelter.weather, now, weather_policy)})
        request = request.model_copy(update={"priority": score(current, request, body.urgency, now, policy)})
        # Serialize competing submissions on the same shelter version in
        # DynamoDB without counting an unreserved request as incoming stock.
        self.tx.update(shelter, shelter)
        self.tx.insert(request, {"urgency": body.urgency, "reason": body.reason})
        return request
