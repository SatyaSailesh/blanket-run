"""Route estimates for progress and emergency backup selection."""

from dataclasses import dataclass
from math import cos, radians

from .contracts.blanket_run import Centre, Coordinate, Delivery, Route, Shelter, Volunteer
from .matching import eligible, journey_inputs
from .repositories import RuleViolation, Snapshot
from .routing import RouteBudgetExhausted, RoutingProvider, distance


def progress(route: Route, position: Coordinate) -> float:
    """Project the reported point onto the nearest segment of the local polyline."""
    closest = float("inf")
    travelled = total = 0.0
    scale = cos(radians(position.latitude))
    for a, b in zip(route.geometry, route.geometry[1:]):
        dx = (b.longitude - a.longitude) * scale
        dy = b.latitude - a.latitude
        x = (position.longitude - a.longitude) * scale
        y = position.latitude - a.latitude
        length = distance(a, b)
        if not length:
            continue
        fraction = max(0., min(1., (x * dx + y * dy) / (dx * dx + dy * dy)))
        error = (x - dx * fraction) ** 2 + (y - dy * fraction) ** 2
        if error < closest:
            closest = error
            travelled = total + length * fraction
        total += length
    return round(100 * travelled / total, 3) if total else 0.0


@dataclass(frozen=True)
class Backup:
    volunteer_id: str
    route: Route
    inputs: list


def waypoint(centre: Centre, meeting: Coordinate | None) -> Centre:
    # Reuse the two-leg routing interface. Never change the inventory origin.
    return centre.model_copy(update={"location": meeting}) if meeting else centre


def find_backup(data: Snapshot, delivery: Delivery, routes: RoutingProvider,
                meeting: Coordinate | None, requested_id: str | None = None) -> Backup | None:
    centre = next((c for c in data.centres if c.centre_id == delivery.centre_id), None)
    shelter = next((s for s in data.shelters if s.shelter_id == delivery.shelter_id), None)
    if not centre or not shelter:
        raise RuleViolation(409, "Missing delivery facility")
    if meeting is None and centre.status != "active":
        return None
    stop = waypoint(centre, meeting)
    volunteers = sorted(
        (v for v in data.volunteers if eligible(v) and v.volunteer_id != delivery.volunteer_id
         and v.capacity_blankets >= delivery.quantity
         and (requested_id is None or v.volunteer_id == requested_id)),
        key=lambda v: (distance(v.location, stop.location), v.volunteer_id),
    )
    best = None
    for index, v in enumerate(volunteers):
        if index >= 10 and best:
            break
        try:
            route = routes.route(v, stop, shelter)
        except RouteBudgetExhausted:
            if not best:
                raise
            break
        if route is None:
            continue
        if not best or (route.source == "simulated", route.duration_minutes, v.volunteer_id) < (
            best.route.source == "simulated", best.route.duration_minutes, best.volunteer_id,
        ):
            best = Backup(v.volunteer_id, route, journey_inputs(v, stop, shelter))
    return best


def validate_backup(backup: Backup, volunteer: Volunteer, task: Delivery, centre: Centre,
                    shelter: Shelter, meeting: Coordinate | None) -> None:
    if (volunteer.volunteer_id == task.volunteer_id or not eligible(volunteer)
            or volunteer.capacity_blankets < task.quantity
            or backup.inputs != journey_inputs(volunteer, waypoint(centre, meeting), shelter)
            or (meeting is None and centre.status != "active")):
        raise RuleViolation(409, "Backup eligibility or route changed. Recheck the assignment.")
