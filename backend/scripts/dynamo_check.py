"""Read-only DynamoDB smoke and ledger checks. Pause writers for cross-table reconciliation."""

import argparse
import json
from collections import Counter

from backend.app.contracts.blanket_run import Centre, Delivery, Donation, Shelter, ShelterRequest, Volunteer
from backend.app.dashboard import ACTIVE, IN_TRANSIT, build_dashboard
from backend.app.dynamo_access import connect
from backend.app.dynamo_repository import KEYS, DynamoRepository
from backend.app.records import Reservation
from backend.app.rules import demand
from backend.app.seed_data import Seed, check
from backend.scripts.generate_dataset import generate


def smoke(repo: DynamoRepository):
    # Point reads exercise actual item decoding. The dashboard uses paginated scans.
    centre, _ = repo.read(Centre, "C001")
    task, _ = repo.read(Delivery, "DEL001")
    dashboard = build_dashboard(repo.snapshot_for("dashboard"))
    check(centre.physical_stock == centre.available_blankets + centre.reserved_blankets,
          "Invalid centre balance")
    check(task.status == "delivered" and task.quantity == task.received_quantity,
          "Historical receipt mismatch")
    check(dashboard.centres >= 20 and dashboard.shelters >= 50 and dashboard.volunteers >= 100,
          "Missing seeded entities")
    return dashboard.model_dump()


def opening_balances(repo, seed):
    # Seed donations fund the seeded centres. Their initial balance before those gifts was zero.
    centres = {c.centre_id: 0 for c in seed.centres} if seed else {}
    shelters = {}
    if seed:
        for need in sorted(seed.needs, key=lambda n: n.observed_at):
            shelters.setdefault(need.shelter_id, need.existing_blankets)
    for page in repo.client.get_paginator("scan").paginate(
        TableName=repo.table("AuditEvents"), ConsistentRead=True,
    ):
        for event in page["Items"]:
            op = event["operation"]["S"]
            if op not in {"createCentre", "createShelter"} and (seed is not None or op != "setup"):
                continue
            for change in json.loads(event["changes"]["S"]):
                if change["before"] is not None or change["kind"] not in {"Centre", "Shelter"}:
                    continue
                balances, field = ((centres, "physical_stock") if change["kind"] == "Centre"
                                   else (shelters, "existing_blankets"))
                check(change["id"] not in balances, "Duplicate facility opening balance")
                balances[change["id"]] = change["after"][field]
    return centres, shelters


def reconcile(repo: DynamoRepository, seed: Seed | None):
    """Check physical stock, commitments, custody and receipts from independent records."""
    opening, existing = opening_balances(repo, seed)
    centres = {c.centre_id: c for c, _, _ in repo.scan(Centre)}
    shelters = {s.shelter_id: s for s, _, _ in repo.scan(Shelter)}
    requests = {r.request_id: r for r, _, _ in repo.scan(ShelterRequest)}
    drivers = {v.volunteer_id: v for v, _, _ in repo.scan(Volunteer)}
    check(centres and centres.keys() == opening.keys() and shelters and shelters.keys() == existing.keys(),
          "Missing facility or opening balance")
    gifts = Counter()
    for donation, private, _ in repo.scan(Donation):
        accepted = private["accepted_quantity"]
        check(donation.centre_id in centres and type(accepted) is int and 0 <= accepted <= donation.quantity
              and (donation.status == "verified") == (accepted > 0), "Invalid donation receipt")
        gifts[donation.centre_id] += accepted

    historical = {d.delivery_id: d for d in seed.deliveries} if seed else {}
    holds = {h.reservation_id: h for h, _, _ in repo.scan(Reservation)}
    assignments = {}
    reserved, picked, received = Counter(), Counter(), Counter()
    committed, delivered, incoming = Counter(), Counter(), Counter()
    transit = 0
    for task, private, _ in repo.scan(Delivery):
        cid, sid, rid, vid = task.centre_id, task.shelter_id, task.request_id, task.volunteer_id
        q = task.quantity
        check(cid in centres and sid in shelters and vid in drivers and rid in requests
              and requests[rid].shelter_id == sid, "Unknown delivery relationship")
        if task.delivery_id in historical:
            check(task == historical.pop(task.delivery_id), "Historical delivery mismatch")
        else:
            hold = holds.pop(private.get("reservation_id"), None)
            state = ("picked_up" if task.status in IN_TRANSIT else
                     "active" if task.status in ACTIVE else task.status)
            check(hold and hold.status == state and hold.expires_at == task.reservation_expires_at
                  and all(getattr(hold, key) == getattr(task, key) for key in (
                      "delivery_id", "request_id", "centre_id", "shelter_id", "volunteer_id", "quantity")),
                  "Reservation mismatch")
        check(private.get("custodian", "") == (vid if task.status in IN_TRANSIT else ""),
              "Custody mismatch")
        check(task.received_quantity == (q if task.status == "delivered" else 0), "Receipt mismatch")
        if task.status in ACTIVE:
            check(vid not in assignments and q <= drivers[vid].capacity_blankets, "Driver overcommitted")
            assignments[vid] = task.delivery_id
            committed[rid] += q
            incoming[sid] += q
            if task.status in IN_TRANSIT:
                picked[cid] += q
                transit += q
            else:
                reserved[cid] += q
        elif task.status == "delivered":
            received[sid] += q
            picked[cid] += q
            delivered[rid] += q

    check(not historical and not holds, "Missing receipt or orphan reservation")
    for vid, v in drivers.items():
        check(v.active_delivery_id == assignments.get(vid, "") and (v.status == "assigned") == (vid in assignments),
              "Driver assignment mismatch")
    for cid, c in centres.items():
        check(c.physical_stock == c.available_blankets + c.reserved_blankets
              and c.reserved_blankets == reserved[cid]
              and opening[cid] + gifts[cid] == c.physical_stock + picked[cid], "Centre balance mismatch")
    for rid, r in requests.items():
        check(r.shelter_id in shelters and r.committed_quantity == committed[rid]
              and r.delivered_quantity == delivered[rid]
              and r.requested_quantity == committed[rid] + delivered[rid] + r.remaining_quantity,
              "Request balance mismatch")
    for sid, s in shelters.items():
        check(s.existing_blankets == existing[sid] + received[sid] and s.committed_blankets == incoming[sid]
              and s.unallocated_demand == demand(s.required_blankets, s.existing_blankets, incoming[sid]),
              "Shelter balance mismatch")
    return dict(reconciled=True, centres=len(centres), opening=sum(opening.values()), accepted=gifts.total(),
                available=sum(c.available_blankets for c in centres.values()), reserved=reserved.total(),
                in_transit=transit, delivered=received.total(), active_drivers=len(assignments))


def target_arguments(parser):
    parser.add_argument("--profile", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--approved-account", required=True)
    parser.add_argument("--prefix", required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["schema", "smoke", "reconcile"])
    target_arguments(parser)
    args = parser.parse_args()
    repo = connect(args.profile, args.region, args.approved_account, args.prefix)
    result = {"active_tables": len(KEYS)}
    if args.operation == "smoke":
        result.update(smoke(repo))
    elif args.operation == "reconcile":
        result.update(reconcile(repo, None if args.prefix.endswith("-race-synthetic") else generate()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
