"""Frozen Phase 2 operations and their role and retry boundaries."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request

from .contracts.blanket_run import (
    Application, Approval, Availability, Centre, CentreCreate, ContractModel, Donation,
    DonationCreate, DonationVerify, RequestCreate, Shelter, ShelterCreate, ShelterRequest,
    Volunteer, VolunteerApply,
)
from .dependencies import Data, User
from .errors import ERROR_RESPONSES
from .priority import assess
from .repositories import T, WritableRepository
from .security import Principal, Role
from .services import Services

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)
Identity = Annotated[str, Path(alias="id", min_length=1)]


def access(*roles: Role) -> dict:
    """Use the same role list for enforcement and Swagger."""
    def authorize(user: User) -> None:
        if roles and user.role not in roles:
            raise HTTPException(403)

    return {
        "dependencies": [Depends(authorize)],
        "openapi_extra": {"x-roles": list(roles) or ["authenticated"]},
    }


@dataclass
class Mutation:
    repository: WritableRepository
    actor: Principal
    operation: str
    key: str
    path_params: dict

    def fingerprint(self, body: ContractModel | None) -> str:
        payload = [self.actor.role, self.actor.entity_id, self.path_params,
                   body.model_dump(mode="json") if body else None]
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def run(self, body: ContractModel, model: type[T], change: Callable[[Services], T]) -> T:
        return self.repository.execute(
            self.actor, self.operation, self.key, self.fingerprint(body), model,
            lambda tx: change(Services(tx, self.actor)),
        )


def mutation(
    request: Request, user: User,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> Mutation:
    if not key.strip() or len(request.headers.getlist("idempotency-key")) != 1:
        raise HTTPException(422)
    request.state.mutation_actor = user
    return Mutation(
        request.app.state.repository, user, request.scope["route"].operation_id,
        key, request.path_params,
    )


Write = Annotated[Mutation, Depends(mutation)]


@router.post("/centres", operation_id="createCentre", **access("admin"))
def create_centre(body: CentreCreate, write: Write) -> Centre:
    return write.run(body, Centre, lambda service: service.create_centre(body))


@router.post("/shelters", operation_id="createShelter", **access("admin", "shelter"))
def create_shelter(body: ShelterCreate, write: Write) -> Shelter:
    return write.run(body, Shelter, lambda service: service.create_shelter(body))


@router.post("/volunteers/apply", operation_id="applyVolunteer", **access())
def apply_volunteer(body: VolunteerApply, write: Write) -> Application:
    return write.run(body, Application, lambda service: service.apply(body))


@router.get("/volunteer-applications", operation_id="listApplications", **access("admin"))
def list_applications(data: Data) -> list[Application]:
    return list(data.applications)


@router.post("/volunteer-applications/{id}/review", operation_id="reviewApplication", **access("admin"))
def review_application(identity: Identity, body: Approval, write: Write) -> Application:
    return write.run(body, Application, lambda service: service.review(identity, body))


@router.post(
    "/volunteers/{id}/availability", operation_id="updateAvailability", **access("admin", "volunteer"),
)
def update_availability(identity: Identity, body: Availability, write: Write) -> Volunteer:
    return write.run(body, Volunteer, lambda service: service.availability(identity, body))


@router.get("/donations", operation_id="listDonations", **access("admin", "centre", "donor"))
def list_donations(user: User, data: Data) -> list[Donation]:
    return [
        d for d in data.donations
        if user.role == "admin"
        or (user.role == "centre" and user.entity_id == d.centre_id)
        or (user.role == "donor" and data.donor_subjects.get(d.donation_id) == user.sub)
    ]


@router.post("/donations", operation_id="createDonation", **access("admin", "donor", "centre"))
def create_donation(body: DonationCreate, write: Write) -> Donation:
    return write.run(body, Donation, lambda service: service.donate(body))


@router.post("/donations/{id}/verify", operation_id="verifyDonation", **access("admin", "centre"))
def verify_donation(identity: Identity, body: DonationVerify, write: Write) -> Donation:
    return write.run(body, Donation, lambda service: service.verify(identity, body))


@router.get("/requests", operation_id="listRequests", **access("admin", "shelter"))
def list_requests(user: User, data: Data, request: Request) -> list[ShelterRequest]:
    engine = request.app.state.allocator
    rows = [r for r in data.requests if user.role == "admin" or r.shelter_id == user.entity_id]
    priorities = assess(data.shelters, rows, data.urgencies, engine.clock(), engine.settings.priority)
    return [
        r.model_copy(update={"priority": priorities[r.request_id]}) if r.request_id in priorities else r
        for r in rows
    ]


@router.post("/requests", operation_id="createRequest", **access("admin", "shelter"))
def create_request(body: RequestCreate, write: Write, request: Request) -> ShelterRequest:
    engine = request.app.state.allocator
    return write.run(body, ShelterRequest, lambda service: service.create_request(
        body, engine.settings.priority, engine.clock(), engine.settings.weather,
    ))
