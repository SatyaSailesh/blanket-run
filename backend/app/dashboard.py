from .contracts.blanket_run import Analytics, Dashboard
from .repositories import Snapshot

IN_TRANSIT = {"in_transit", "handover_pending"}
ACTIVE = {"pending_acceptance", "reserved", "en_route_pickup"} | IN_TRANSIT


def build_dashboard(data: Snapshot) -> Dashboard:
    # Handover leaves the blankets in the current volunteer's custody.
    pending = {"pending_allocation", "partially_allocated"}
    return Dashboard(
        centres=len(data.centres),
        shelters=len(data.shelters),
        volunteers=len(data.volunteers),
        available_blankets=sum(c.available_blankets for c in data.centres),
        reserved_blankets=sum(c.reserved_blankets for c in data.centres),
        in_transit_blankets=sum(d.quantity for d in data.deliveries if d.status in IN_TRANSIT),
        delivered_blankets=sum(
            d.received_quantity for d in data.deliveries if d.status == "delivered"
        ),
        pending_requests=sum(r.status in pending for r in data.requests),
        active_deliveries=sum(d.status in ACTIVE for d in data.deliveries),
        emergency_requests=sum(d.status == "handover_pending" for d in data.deliveries),
        unmet_demand=sum(s.unallocated_demand for s in data.shelters),
        data_mode="synthetic",
    )


def build_analytics(data: Snapshot, blocked_conflicts: int) -> Analytics:
    confirmed = [d for d in data.deliveries if d.status == "delivered" and d.received_quantity > 0]

    def fulfilled(critical: bool) -> float:
        requests = {r.request_id: r.requested_quantity for r in data.requests
                    if r.status != "cancelled" and (not critical or r.priority.level == "high")}
        requested = sum(requests.values())
        received = sum(d.received_quantity for d in confirmed if d.request_id in requests)
        return round(100 * received / requested, 2) if requested else 0.0

    return Analytics(
        demand_fulfilment_percent=fulfilled(False), critical_fulfilment_percent=fulfilled(True),
        blocked_conflicts=blocked_conflicts, confirmed_deliveries=len(confirmed),
        total_distance_km=round(sum(d.route.distance_km for d in confirmed), 3),
        data_mode="synthetic",
    )
