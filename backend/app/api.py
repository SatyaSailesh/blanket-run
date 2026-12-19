from fastapi import APIRouter, Depends, Request

from .contracts.blanket_run import Centre, Dashboard, Health, Shelter, Volunteer
from .dashboard import build_dashboard
from .dependencies import Data, User, require_admin
from .errors import ERROR_RESPONSES
from .priority import rank

VERSION = "1.0.0"
router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)
AUTHENTICATED = {"x-roles": ["authenticated"]}


@router.get(
    "/health", operation_id="health", openapi_extra={"security": [], "x-roles": ["public"]}
)
def health() -> Health:
    return Health(status="ok", contract_version=VERSION)


@router.get("/dashboard", operation_id="dashboard", openapi_extra=AUTHENTICATED)
def dashboard(user: User, data: Data) -> Dashboard:
    """Network totals from the synthetic records, without individual contact data."""
    return build_dashboard(data)


@router.get("/centres", operation_id="listCentres", openapi_extra=AUTHENTICATED)
def list_centres(user: User, data: Data) -> list[Centre]:
    """Admins see all centres. Centre accounts see their own record."""
    return [
        centre
        for centre in data.centres
        if user.role == "admin" or (user.role == "centre" and user.entity_id == centre.centre_id)
    ]


@router.get("/shelters", operation_id="listShelters", openapi_extra=AUTHENTICATED)
def list_shelters(user: User, data: Data, request: Request) -> list[Shelter]:
    """Admins see all shelters. Shelter accounts see their own record."""
    rows = [
        shelter
        for shelter in data.shelters
        if user.role == "admin" or (user.role == "shelter" and user.entity_id == shelter.shelter_id)
    ]
    engine = getattr(request.app.state, "allocator", None)
    if engine is None:
        return rows
    ranked = rank(rows, data.requests, data.urgencies, engine.clock(), engine.settings.priority)
    scored = {s.shelter_id: s for s in ranked}
    return [scored.get(s.shelter_id, s) for s in rows]


@router.get(
    "/volunteers",
    operation_id="listVolunteers",
    openapi_extra={"x-roles": ["admin"]},
    dependencies=[Depends(require_admin)],
)
def list_volunteers(data: Data) -> list[Volunteer]:
    """Only admins can read volunteer contacts and locations."""
    return list(data.volunteers)
