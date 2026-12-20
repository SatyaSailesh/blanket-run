"""Advisory greedy allocation over a local copy of unreserved supply."""

from .contracts.blanket_run import AllocationCandidate, Centre, Shelter, ShelterRequest, Volunteer
from .priority import OPEN
from .repositories import RuleViolation, Snapshot
from .routing import RouteBudgetExhausted, RoutingProvider, distance
from .rules import demand


def eligible(volunteer: Volunteer) -> bool:
    return (
        volunteer.status == "available" and volunteer.verification_status == "approved"
        and not volunteer.active_delivery_id and volunteer.vehicle_type != "none"
        and volunteer.capacity_blankets > 0
    )


def available(centre: Centre) -> bool:
    return (
        centre.status == "active" and centre.available_blankets > 0
        and centre.physical_stock == centre.available_blankets + centre.reserved_blankets
    )


def remaining(request: ShelterRequest, shelter: Shelter) -> int:
    if request.status not in OPEN or shelter.status != "active" or request.shelter_id != shelter.shelter_id:
        return 0
    outstanding = demand(shelter.required_blankets, shelter.existing_blankets, shelter.committed_blankets)
    left = request.requested_quantity - request.committed_quantity - request.delivered_quantity
    if left != request.remaining_quantity or outstanding != shelter.unallocated_demand:
        raise RuleViolation(409, "Request or shelter counters require reconciliation")
    return min(left, outstanding)


def journey_inputs(v: Volunteer, c: Centre, s: Shelter) -> list:
    return [v.vehicle_type, v.location.model_dump(), c.location.model_dump(), s.location.model_dump()]


def _pairs(centres, volunteers, shelter, stock, limit, nearby_only):
    for c in centres[:5] if nearby_only else centres:
        nearby = sorted(volunteers, key=lambda v: (distance(v.location, c.location), v.volunteer_id))
        onward = distance(c.location, shelter.location)
        for v in nearby[:10] if nearby_only else nearby:
            qty = min(limit, stock[c.centre_id], v.capacity_blankets)
            yield qty, distance(v.location, c.location) + onward, c, v


def _choose(centres, volunteers, shelter, stock, limit, routes):
    # Expand a geographic shortlist if it cannot supply the best feasible quantity.
    best_quantity = min(limit, max(stock[c.centre_id] for c in centres),
                        max(v.capacity_blankets for v in volunteers))
    checked = set()
    best = None
    for nearby_only in (True, False):
        pairs = _pairs(centres, volunteers, shelter, stock, limit, nearby_only)
        if nearby_only:
            # Spend a small call budget on high-capacity pairs first. Air distance
            # only orders lookups, never substitutes for a provider's road time.
            pairs = sorted(pairs, key=lambda p: (-p[0], p[1], p[2].centre_id, p[3].volunteer_id))
        for qty, _, c, v in pairs:
            pair = c.centre_id, v.volunteer_id
            if pair in checked or (best and qty < -best[0]):
                continue
            checked.add(pair)
            try:
                route = routes.route(v, c, shelter)
            except RouteBudgetExhausted:
                if best is None:
                    raise
                return _candidate(best, shelter)
            if route is not None:
                duration = (route.source == "simulated", route.duration_minutes / qty)
                choice = (-qty, duration, *pair, route, c, v)
                if not best or choice[:4] < best[:4]:
                    best = choice
        if best and -best[0] == best_quantity:
            break
    if not best:
        return None
    return _candidate(best, shelter)


def _candidate(best, shelter):
    negative, _, cid, vid, route, centre, volunteer = best
    candidate = AllocationCandidate(
        centre_id=cid, shelter_id=shelter.shelter_id, volunteer_id=vid,
        quantity=-negative, route=route,
    )
    return candidate, journey_inputs(volunteer, centre, shelter)


def propose(data: Snapshot, request_id: str, routes: RoutingProvider, budget: int | None = None,
            *, choose=_choose):
    request = next((r for r in data.requests if r.request_id == request_id), None)
    if request is None:
        raise RuleViolation(404, "Request not found")
    shelter = next((s for s in data.shelters if s.shelter_id == request.shelter_id), None)
    if not shelter or request.status not in OPEN or shelter.status != "active":
        raise RuleViolation(409, "An open request and active shelter are required")
    left = remaining(request, shelter)
    if budget is not None:
        left = min(left, budget)
    centres = sorted(
        (c for c in data.centres if available(c)),
        key=lambda c: (distance(c.location, shelter.location), c.centre_id),
    )
    volunteers = [v for v in data.volunteers if eligible(v)]
    stock = {c.centre_id: c.available_blankets for c in centres}
    tasks = []
    while left and centres and volunteers:
        try:
            choice = choose(centres, volunteers, shelter, stock, left, routes)
        except RouteBudgetExhausted:
            # Retain verified journeys in a partial preview. Never invent the next leg.
            if not tasks:
                raise
            break
        if not choice:
            break
        tasks.append(choice)
        candidate, _ = choice
        left -= candidate.quantity
        stock[candidate.centre_id] -= candidate.quantity
        centres = [c for c in centres if stock[c.centre_id]]
        volunteers = [v for v in volunteers if v.volunteer_id != candidate.volunteer_id]
    return tasks, request.remaining_quantity - sum(item.quantity for item, _ in tasks)
