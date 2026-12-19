from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from .allocation import Allocator
from .contracts.blanket_run import (
    AllocationApprove, AllocationInput, AllocationPlan, AllocationResult, Delivery, Shelter,
)
from .dependencies import Data, User
from .errors import ERROR_RESPONSES
from .management import Identity, Write, access
from .priority import rank
from .security import Principal

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)


def allocator(request: Request) -> Allocator:
    return request.app.state.allocator


Engine = Annotated[Allocator, Depends(allocator)]


@router.get("/priorities", operation_id="listPriorities", **access("admin", "shelter"))
def priorities(user: User, data: Data, engine: Engine) -> list[Shelter]:
    """One row per active shelter with outstanding requests, highest priority first."""
    shelters = [s for s in data.shelters if user.role == "admin" or user.entity_id == s.shelter_id]
    return rank(shelters, data.requests, data.urgencies, engine.clock(), engine.settings.priority)


@router.post("/allocations", operation_id="planAllocation", **access("admin"))
def preview(body: AllocationInput, write: Write, engine: Engine) -> AllocationPlan:
    return engine.preview(write, body)


@router.post("/allocations/approve", operation_id="approveAllocation", **access("admin"))
def approve(body: AllocationApprove, write: Write, engine: Engine) -> AllocationResult:
    return engine.approve(write, body)


def visible(user: Principal, delivery: Delivery) -> bool:
    if user.role == "admin":
        return True
    return user.entity_id is not None and user.entity_id == {
        "centre": delivery.centre_id,
        "volunteer": delivery.volunteer_id,
        "shelter": delivery.shelter_id,
    }.get(user.role)


@router.get("/deliveries", operation_id="listDeliveries",
            **access("admin", "volunteer", "centre", "shelter"))
def deliveries(user: User, data: Data) -> list[Delivery]:
    return [d for d in data.deliveries if visible(user, d)]


@router.get("/deliveries/{id}", operation_id="getDelivery",
            **access("admin", "volunteer", "centre", "shelter"))
def delivery_detail(identity: Identity, user: User, data: Data) -> Delivery:
    for delivery in data.deliveries:
        if delivery.delivery_id == identity:
            if not visible(user, delivery):
                raise HTTPException(403)
            return delivery
    raise HTTPException(404)
