from .contracts.blanket_run import Dashboard
from .repositories import Snapshot


def build_dashboard(data: Snapshot) -> Dashboard:
    # Handover leaves the blankets in the current volunteer's custody.
    in_transit = {"in_transit", "handover_pending"}
    active = {"pending_acceptance", "reserved", "en_route_pickup"} | in_transit
    pending = {"pending_allocation", "partially_allocated"}
    return Dashboard(
        centres=len(data.centres),
        shelters=len(data.shelters),
        volunteers=len(data.volunteers),
        available_blankets=sum(c.available_blankets for c in data.centres),
        reserved_blankets=sum(c.reserved_blankets for c in data.centres),
        in_transit_blankets=sum(d.quantity for d in data.deliveries if d.status in in_transit),
        delivered_blankets=sum(
            d.received_quantity for d in data.deliveries if d.status == "delivered"
        ),
        pending_requests=sum(r.status in pending for r in data.requests),
        active_deliveries=sum(d.status in active for d in data.deliveries),
        emergency_requests=sum(d.status == "handover_pending" for d in data.deliveries),
        unmet_demand=sum(s.unallocated_demand for s in data.shelters),
        data_mode="synthetic",
    )
