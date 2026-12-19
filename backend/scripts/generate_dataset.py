"""Generate one portable, synthetic Delhi dataset and optionally seed local storage."""

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from random import Random

from backend.app.contracts.blanket_run import (
    Centre, Coordinate, Delivery, Donation, Emergency, Population, Route, Shelter,
    ShelterRequest, Volunteer, VolunteerApply, Weather,
)
from backend.app.rules import demand, unscored
from backend.app.seed_data import EmergencyCase, NeedRecord, Seed

SEED = 20261219
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
# Approximate locality anchors. Offsets describe fictional sites, never real facilities.
LOCALITIES = (
    ("Rohini", 28.738, 77.083), ("Dwarka", 28.592, 77.046),
    ("Saket", 28.524, 77.206), ("Karol Bagh", 28.652, 77.190),
    ("Janakpuri", 28.621, 77.087), ("Lajpat Nagar", 28.568, 77.244),
    ("Pitampura", 28.700, 77.132), ("Mayur Vihar", 28.609, 77.295),
    ("Shahdara", 28.673, 77.289), ("Vasant Kunj", 28.529, 77.155),
    ("Hauz Khas", 28.550, 77.206), ("Rajouri Garden", 28.646, 77.120),
    ("Narela", 28.853, 77.092), ("Civil Lines", 28.679, 77.226),
    ("Kalkaji", 28.541, 77.259), ("Punjabi Bagh", 28.668, 77.132),
    ("Patparganj", 28.620, 77.288), ("Okhla", 28.538, 77.284),
    ("Model Town", 28.704, 77.193), ("Najafgarh", 28.610, 76.985),
)


def generate() -> Seed:
    rng = Random(SEED)

    def site(i):
        name, lat, lon = LOCALITIES[i % len(LOCALITIES)]
        return name, Coordinate(latitude=round(lat + rng.uniform(-.006, .006), 5),
                                longitude=round(lon + rng.uniform(-.006, .006), 5))

    # Complementary pairs vary the individual stocks while fixing the totals.
    offsets = rng.sample(range(10, 111), 10)
    stocks = [250 + sign * offset for offset in offsets for sign in (-1, 1)]
    quantities = []
    for _ in range(50):
        quantity = rng.randint(5, 15)
        quantities.extend((quantity, 20 - quantity))
    rng.shuffle(quantities)
    centres, donations = [], []
    for i, stock in enumerate(stocks):
        cid = f"C{i + 1:03}"
        area, location = site(i)
        centres.append(Centre(
            centre_id=cid, name=f"Demo {area} Centre", contact_name=f"Demo Manager {cid}",
            contact_number=f"DEMO-{cid}", address=f"Fictional site {cid}, {area}, Delhi",
            location=location, physical_stock=stock, available_blankets=stock,
            reserved_blankets=0, status="active",
        ))
        # Each centre supplied every 20th historical delivery.
        receipts = stock + sum(quantities[i::20])
        cuts = [0, *sorted(rng.sample(range(1, receipts), 24)), receipts]
        for j, (left, right) in enumerate(zip(cuts, cuts[1:])):
            number = i * 25 + j + 1
            donations.append(Donation(
                donation_id=f"DON{number:04}", centre_id=cid, donor_name=f"Demo Donor {number}",
                quantity=right - left, status="verified", created_at=START + timedelta(minutes=number),
            ))

    volunteers, profiles = [], {}
    for i in range(100):
        vid = f"V{i + 1:03}"
        area, location = site(i)
        vehicle, capacity = rng.choice([("bike", 15), ("car", 50), ("van", 100), ("truck", 200)])
        profile = VolunteerApply(
            name=f"Demo Volunteer {vid}", contact_number=f"DEMO-{vid}",
            email=f"{vid}@example.invalid", address=f"Demo {vid}, {area}, Delhi",
            location=location, vehicle_type=vehicle, capacity_blankets=capacity, available=i % 5 != 0,
            verification_document_id=f"DEMO-DOC-{vid}", license_document_id=f"DEMO-LIC-{vid}",
        )
        profiles[vid] = profile
        volunteers.append(Volunteer(
            volunteer_id=vid, name=profile.name, contact_number=profile.contact_number,
            location=location, vehicle_type=vehicle, capacity_blankets=capacity,
            status="available" if profile.available else "unavailable",
            active_delivery_id="", verification_status="approved",
        ))

    shelters, needs, requests, deliveries = [], [], [], []
    for i in range(50):
        sid = f"S{i + 1:03}"
        area, location = site(i + 7)
        existing = rng.randint(3, 32)
        for day in range(4):
            if day in (1, 2):
                index = i + 50 * (day - 1)
                qty = quantities[index]
                centre = centres[index % 20]
                when = START + timedelta(days=day, minutes=i * 5)
                rid = f"REQ{index + 1:03}"
                requests.append(ShelterRequest(
                    request_id=rid, shelter_id=sid, requested_quantity=qty,
                    committed_quantity=0, delivered_quantity=qty, remaining_quantity=0,
                    priority=unscored(), status="fulfilled", created_at=when,
                ))
                deliveries.append(Delivery(
                    delivery_id=f"DEL{index + 1:03}", request_id=rid, centre_id=centre.centre_id,
                    shelter_id=sid, volunteer_id=volunteers[index].volunteer_id,
                    quantity=qty, received_quantity=qty, status="delivered",
                    route=Route(distance_km=rng.randint(5, 55), duration_minutes=rng.randint(20, 90),
                                geometry=[centre.location, location], source="simulated",
                                calculated_at=when),
                    position=location, tracking_mode="simulated",
                    reservation_expires_at=when + timedelta(hours=2),
                    updated_at=when + timedelta(hours=3),
                ))
                existing += qty
            bins = [rng.randint(4, 28), rng.randint(35, 90), rng.randint(3, 20),
                    rng.randint(2, 15), rng.randint(1, 10), rng.randint(0, 4)]
            population = Population(
                children_0_7=bins[0], residents_8_59=bins[1], elderly_60_69=bins[2],
                elderly_70_79=bins[3], elderly_80_89=bins[4], elderly_90_plus=bins[5],
                total=sum(bins),
            )
            observation = START + timedelta(days=day, hours=18)
            needs.append(NeedRecord(
                need_id=f"NEED-{sid}-{day}", shelter_id=sid, observed_at=observation,
                population=population, existing_blankets=existing, required_blankets=population.total,
            ))
        temperature = rng.randint(3, 14)
        remaining = demand(population.total, existing)
        shelters.append(Shelter(
            shelter_id=sid, name=f"Demo {area} Shelter {sid}", contact_name=f"Demo Manager {sid}",
            contact_number=f"DEMO-{sid}", address=f"Fictional site {sid}, {area}, Delhi",
            location=location, population=population, existing_blankets=existing,
            required_blankets=population.total, committed_blankets=0, unallocated_demand=remaining,
            weather=Weather(temperature_c=temperature, apparent_temperature_c=temperature - 2,
                            forecast_min_c=temperature - 3, observed_at=observation,
                            source="simulated", stale=True),
            priority=unscored(), status="active",
        ))
        if i % 5 == 4 and remaining > 0:
            amount = min(remaining, 15)
            requests.append(ShelterRequest(
                request_id=f"OPEN-{sid}", shelter_id=sid, requested_quantity=amount,
                committed_quantity=0, delivered_quantity=0, remaining_quantity=amount,
                status="pending_allocation", priority=unscored(), created_at=observation,
            ))

    emergencies = []
    for i, delivery in enumerate(deliveries[:20]):
        stage = "before_pickup" if i % 2 == 0 else "after_pickup"
        backup = volunteers[75 + i]
        emergencies.append(EmergencyCase(
            scenario_id=f"CASE{i + 1:03}", delivery_id=delivery.delivery_id, stage=stage,
            report=Emergency(
                reason=("vehicle_breakdown", "road_blockage", "unavailable", "other")[(i // 2) % 4],
                position=delivery.route.geometry[i % 2], note=f"Simulated {stage} exercise {i + 1}",
            ),
            backup_volunteer_id=backup.volunteer_id if backup.status == "available" else None,
        ))
    return Seed(
        seed=SEED, centres=centres, shelters=shelters, volunteers=volunteers, profiles=profiles,
        donations=donations, needs=needs, deliveries=deliveries, requests=requests,
        emergencies=emergencies,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Validate a previously exported seed")
    parser.add_argument("--output", type=Path, help="Export to a new JSON file")
    parser.add_argument("--database", type=Path, help="Seed an empty local SQLite database")
    args = parser.parse_args()
    data = Seed.model_validate_json(args.input.read_bytes()) if args.input else generate()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as stream:
            stream.write(data.model_dump_json(indent=2).encode())
    if args.database:
        from backend.app.sqlite_repository import SQLiteRepository

        repository = SQLiteRepository(args.database)
        if not repository.initialize(lambda: data):
            parser.error("Database already initialized. Use a fresh path to preserve existing data.")
    print(json.dumps(data.summary(), indent=2))


if __name__ == "__main__":
    main()
