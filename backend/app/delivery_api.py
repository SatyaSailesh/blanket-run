"""Frozen v1 delivery actions and operator views."""

from fastapi import APIRouter, Request

from .contracts.blanket_run import (
    Analytics, Cancel, Completion, Delivery, Emergency, Handover, LocationUpdate, MapData, Pickup,
)
from .dashboard import ACTIVE, build_analytics
from .dependencies import Data
from .dispatch_api import Engine
from .errors import ERROR_RESPONSES
from .lifecycle import ROLES, execute_delivery
from .management import Identity, Write, access
from .priority import rank

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)


def action(path: str, operation: str):
    return router.post("/deliveries/{id}/" + path, operation_id=operation, **access(*ROLES[operation]))


@action("claim", "claimDelivery")
def claim(identity: Identity, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, None, engine.routes, engine.clock)


@action("start", "startPickupJourney")
def start(identity: Identity, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, None, engine.routes, engine.clock)


@action("pickup", "confirmPickup")
def pickup(identity: Identity, body: Pickup, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@action("location", "updateLocation")
def location(identity: Identity, body: LocationUpdate, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@action("complete", "completeDelivery")
def complete(identity: Identity, body: Completion, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@action("emergency", "reportEmergency")
def emergency(identity: Identity, body: Emergency, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@action("handover", "confirmHandover")
def handover(identity: Identity, body: Handover, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@action("cancel", "cancelDelivery")
def cancel(identity: Identity, body: Cancel, write: Write, engine: Engine) -> Delivery:
    return execute_delivery(write, identity, body, engine.routes, engine.clock)


@router.get("/map", operation_id="getMap", **access("admin"))
def map_data(data: Data, engine: Engine) -> MapData:
    ranked = rank(data.shelters, data.requests, data.urgencies, engine.clock(), engine.settings.priority)
    scored = {s.shelter_id: s for s in ranked}
    return MapData(
        centres=list(data.centres), volunteers=list(data.volunteers),
        shelters=[scored.get(s.shelter_id, s) for s in data.shelters],
        deliveries=[d for d in data.deliveries if d.status in ACTIVE],
    )


@router.get("/analytics", operation_id="analytics", **access("admin"))
def analytics(data: Data, request: Request) -> Analytics:
    return build_analytics(data, request.app.state.repository.count_conflicts())
