"""Portable synthetic seed. Only the enclosing history records are storage-specific."""

from collections import Counter
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, model_validator

from .contracts.blanket_run import (
    Centre, ContractModel, Delivery, Donation, Emergency, Population, Shelter,
    ShelterRequest, Volunteer, VolunteerApply,
)
from .rules import contact_key, demand, population_valid, valid_capacity


class NeedRecord(ContractModel):
    need_id: str
    shelter_id: str
    observed_at: datetime
    population: Population
    existing_blankets: int = Field(ge=0)
    required_blankets: int = Field(ge=0)


class EmergencyCase(ContractModel):
    scenario_id: str
    delivery_id: str
    stage: Literal["before_pickup", "after_pickup"]
    report: Emergency
    backup_volunteer_id: str | None


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


class Seed(ContractModel):
    seed: int
    centres: list[Centre]
    shelters: list[Shelter]
    volunteers: list[Volunteer]
    profiles: dict[str, VolunteerApply]
    donations: list[Donation]
    requests: list[ShelterRequest]
    deliveries: list[Delivery]
    needs: list[NeedRecord]
    emergencies: list[EmergencyCase]

    @model_validator(mode="after")
    def validate_history(self) -> "Seed":
        seen = set()
        for rows, key, expected in (
            (self.centres, "centre_id", 20), (self.shelters, "shelter_id", 50),
            (self.volunteers, "volunteer_id", 100), (self.donations, "donation_id", 500),
            (self.needs, "need_id", 200), (self.deliveries, "delivery_id", 100),
            (self.emergencies, "scenario_id", 20), (self.requests, "request_id", None),
        ):
            check(expected is None or len(rows) == expected, f"Incorrect count for {key}")
            for row in rows:
                identity = getattr(row, key)
                check(bool(identity.strip()) and identity not in seen, f"Invalid or duplicate {key}")
                seen.add(identity)

        contacts = set()
        for entity in [*self.centres, *self.shelters, *self.volunteers]:
            key = contact_key(entity.contact_number)
            check(entity.contact_number.startswith("DEMO-") and key not in contacts,
                  "Invalid or duplicate fictional contact")
            contacts.add(key)

        centres = {c.centre_id: c for c in self.centres}
        shelters = {s.shelter_id: s for s in self.shelters}
        volunteers = {v.volunteer_id: v for v in self.volunteers}
        requests = {r.request_id: r for r in self.requests}
        deliveries = {d.delivery_id: d for d in self.deliveries}
        check(self.profiles.keys() == volunteers.keys(), "Missing volunteer profile")
        timestamps = [
            *(d.created_at for d in self.donations), *(r.created_at for r in self.requests),
            *(n.observed_at for n in self.needs), *(s.weather.observed_at for s in self.shelters),
            *(t for d in self.deliveries
              for t in (d.updated_at, d.reservation_expires_at, d.route.calculated_at)),
        ]
        check(all(t.utcoffset() == timedelta(0) for t in timestamps), "Use UTC timestamps")
        for vid, v in volunteers.items():
            profile = self.profiles[vid]
            check(profile.contact_number == v.contact_number and profile.name == v.name
                  and profile.location == v.location and profile.vehicle_type == v.vehicle_type
                  and profile.capacity_blankets == v.capacity_blankets
                  and profile.available == (v.status == "available")
                  and profile.email.endswith(".invalid")
                  and profile.verification_document_id.startswith("DEMO-")
                  and profile.license_document_id.startswith("DEMO-"), "Invalid demo profile")
            check(valid_capacity(v.vehicle_type, v.capacity_blankets)
                  and v.verification_status == "approved" and not v.active_delivery_id
                  and v.status != "assigned", "Invalid volunteer")

        movements = []
        for donation in self.donations:
            check(donation.centre_id in centres and donation.status == "verified",
                  "Invalid historical donation")
            movements.append((donation.created_at, donation.centre_id, donation.quantity))
        received = Counter()
        for d in self.deliveries:
            check(d.centre_id in centres and d.shelter_id in shelters
                  and d.volunteer_id in volunteers and d.request_id in requests
                  and requests[d.request_id].shelter_id == d.shelter_id, "Orphan delivery")
            check(d.status == "delivered" and d.received_quantity == d.quantity
                  and d.quantity <= volunteers[d.volunteer_id].capacity_blankets
                  and d.tracking_mode == "simulated" and d.route.source == "simulated"
                  and d.route.geometry[0:1] == [centres[d.centre_id].location]
                  and d.route.geometry[-1:] == [shelters[d.shelter_id].location]
                  and requests[d.request_id].created_at <= d.route.calculated_at <= d.updated_at,
                  "Invalid delivery")
            movements.append((d.route.calculated_at, d.centre_id, -d.quantity))
            received[d.request_id] += d.received_quantity
        stock = Counter()
        for _, centre_id, change in sorted(movements):
            stock[centre_id] += change
            check(stock[centre_id] >= 0, "Pickup before stock was available")
        for c in self.centres:
            check(stock[c.centre_id] == c.physical_stock == c.available_blankets
                  and c.reserved_blankets == 0, "Unreconciled centre inventory")
        check(sum(stock.values()) == 5000, "Expected 5,000 blankets after historical pickup")

        pending = Counter()
        for r in self.requests:
            check(r.shelter_id in shelters and r.committed_quantity == 0
                  and r.delivered_quantity == received[r.request_id]
                  and r.remaining_quantity == r.requested_quantity - r.delivered_quantity
                  and r.status == ("pending_allocation" if r.remaining_quantity else "fulfilled"),
                  "Incorrect request history")
            pending[r.shelter_id] += r.remaining_quantity
        for sid, s in shelters.items():
            history = sorted((n for n in self.needs if n.shelter_id == sid),
                             key=lambda n: n.observed_at)
            check(len(history) == 4 and len({n.observed_at for n in history}) == 4,
                  "Expected four observations per shelter")
            for n in history:
                delivered = sum(d.received_quantity for d in self.deliveries
                                if d.shelter_id == sid and d.updated_at <= n.observed_at)
                check(population_valid(n.population)
                      and n.existing_blankets == history[0].existing_blankets + delivered,
                      "Population or shelter inventory mismatch")
            check(all(d.updated_at <= history[-1].observed_at for d in self.deliveries
                      if d.shelter_id == sid), "Shelter observation predates completion")
            check(history[-1].population == s.population and s.weather.source == "simulated"
                  and history[-1].existing_blankets == s.existing_blankets
                  and history[-1].required_blankets == s.required_blankets
                  and s.committed_blankets == 0
                  and s.unallocated_demand == demand(s.required_blankets, s.existing_blankets)
                  and pending[sid] <= s.unallocated_demand, "Incorrect current shelter demand")
        for case in self.emergencies:
            check(case.delivery_id in deliveries, "Orphan emergency scenario")
            if case.backup_volunteer_id is not None:
                original = deliveries[case.delivery_id]
                backup = volunteers.get(case.backup_volunteer_id)
                check(backup is not None and backup.volunteer_id != original.volunteer_id
                      and backup.status == "available"
                      and backup.capacity_blankets >= original.quantity, "Invalid backup")
        return self

    def summary(self) -> dict[str, int]:
        return {
            "seed": self.seed, "centres": len(self.centres), "shelters": len(self.shelters),
            "volunteers": len(self.volunteers), "donations": len(self.donations),
            "needs": len(self.needs), "requests": len(self.requests),
            "deliveries": len(self.deliveries), "emergencies": len(self.emergencies),
            "verified_blankets": sum(d.quantity for d in self.donations),
            "delivered_blankets": sum(d.received_quantity for d in self.deliveries),
            "available_blankets": sum(c.available_blankets for c in self.centres),
        }

    def storage_rows(self):
        """One shared mapping from validated seed to public records and private metadata."""
        for group in (self.centres, self.shelters, self.deliveries, self.needs, self.emergencies):
            for row in group:
                yield row, {}
        for v in self.volunteers:
            yield v, {"profile": self.profiles[v.volunteer_id].model_dump(mode="json")}
        for d in self.donations:
            yield d, {"owner": f"demo-donor-{d.donation_id}", "accepted_quantity": d.quantity}
        for r in self.requests:
            yield r, {"urgency": "medium", "reason": "Synthetic winter relief"}
