"""Storage-only reservation fields and common audit projections."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .contracts.blanket_run import (
    AllocationPlan, Application, Centre, ContractModel, Delivery, Donation, Shelter,
    ShelterRequest, Volunteer, Weather,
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
    status: Literal["active", "expired", "cancelled", "picked_up", "delivered"]
    expires_at: datetime


class VerificationCode(ContractModel):
    delivery_id: str
    purpose: Literal["handover", "receipt"]
    volunteer_id: str
    backup_volunteer_id: str
    digest: str = Field(repr=False)
    expires_at: datetime
    attempts: int = Field(default=0, ge=0)
    used: bool = False


class WeatherEntry(ContractModel):
    location_key: str
    weather: Weather
    fetched_at: datetime


IDS = {
    Centre: "centre_id", Shelter: "shelter_id", Volunteer: "volunteer_id",
    Application: "application_id", Donation: "donation_id", ShelterRequest: "request_id",
    Delivery: "delivery_id", NeedRecord: "need_id", EmergencyCase: "scenario_id",
    AllocationPlan: "plan_id", Reservation: "reservation_id",
    VerificationCode: "delivery_id", WeatherEntry: "location_key",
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
        "purpose", "backup_volunteer_id", "attempts", "used", "received_quantity",
        "delivered_quantity", "tracking_mode", "updated_at", "fetched_at",
    }
    result = record.model_dump(mode="json", include=fields)
    if isinstance(record, AllocationPlan):
        result.update(
            algorithm="greedy-v1",
            selection=("Maximize feasible quantity, prefer road results to simulations at equal load, "
                       "then minimize journey minutes per blanket and break ties by IDs."),
            proposed=[{
                "centre_id": c.centre_id, "volunteer_id": c.volunteer_id, "quantity": c.quantity,
                "route_source": c.route.source,
                **({"minutes_per_blanket": round(c.route.duration_minutes / c.quantity, 4)}
                   if c.route.source == "simulated" else {}),
            } for c in record.candidates],
        )
    if isinstance(record, Delivery):
        result.update(route_source=record.route.source)
        if record.route.source == "simulated":
            result.update(duration_minutes=record.route.duration_minutes,
                          minutes_per_blanket=round(record.route.duration_minutes / record.quantity, 4))
    return result


def operational_details(record: ContractModel, details: dict) -> dict:
    """Drop old route projections even when expiry updates a delivery directly."""
    if isinstance(record, Delivery) and record.route.source != "simulated":
        return {k: v for k, v in details.items() if k != "progress_percent"}
    return details


def audit_details(details: dict) -> dict:
    return {k: details[k] for k in (
        "custodian", "reservation_id", "emergency_reason", "suggested_backup",
        "progress_percent", "forecast_alert",
    ) if k in details}
