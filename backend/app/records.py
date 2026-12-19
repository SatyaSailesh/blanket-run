"""Storage-only reservation fields and common audit projections."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .contracts.blanket_run import (
    AllocationPlan, Application, Centre, ContractModel, Delivery, Donation, Shelter,
    ShelterRequest, Volunteer,
)
from .rules import contact_key
from .seed_data import EmergencyCase, NeedRecord


class Reservation(ContractModel):
    reservation_id: str
    plan_id: str
    delivery_id: str
    request_id: str
    centre_id: str
    shelter_id: str
    volunteer_id: str
    quantity: int = Field(gt=0)
    status: Literal["active", "expired"]
    expires_at: datetime


IDS = {
    Centre: "centre_id", Shelter: "shelter_id", Volunteer: "volunteer_id",
    Application: "application_id", Donation: "donation_id", ShelterRequest: "request_id",
    Delivery: "delivery_id", NeedRecord: "need_id", EmergencyCase: "scenario_id",
    AllocationPlan: "plan_id", Reservation: "reservation_id",
}


def contact(record: ContractModel, details: dict) -> str | None:
    if isinstance(record, (Centre, Shelter, Volunteer)):
        return contact_key(record.contact_number)
    if isinstance(record, Application) and record.status == "pending_verification":
        return contact_key(details["profile"]["contact_number"])
    return None


def summary(record: ContractModel) -> dict:
    # Exclude contact information, private documents and positions.
    fields = {
        "status", "physical_stock", "available_blankets", "reserved_blankets",
        "existing_blankets", "required_blankets", "committed_blankets", "unallocated_demand",
        "quantity", "requested_quantity", "remaining_quantity", "capacity_blankets",
        "centre_id", "shelter_id", "volunteer_id", "active_delivery_id", "delivery_id",
        "request_id", "plan_id", "reservation_id", "committed_quantity", "expires_at",
    }
    result = record.model_dump(mode="json", include=fields)
    if isinstance(record, AllocationPlan):
        result.update(
            algorithm="greedy-v1",
            selection="Maximize feasible quantity, then minimize journey minutes per blanket, then IDs.",
            proposed=[{
                "centre_id": c.centre_id, "volunteer_id": c.volunteer_id, "quantity": c.quantity,
                "minutes_per_blanket": round(c.route.duration_minutes / c.quantity, 4),
                "route_source": c.route.source,
            } for c in record.candidates],
        )
    if isinstance(record, Delivery):
        result.update(route_source=record.route.source, duration_minutes=record.route.duration_minutes,
                      minutes_per_blanket=round(record.route.duration_minutes / record.quantity, 4))
    return result
