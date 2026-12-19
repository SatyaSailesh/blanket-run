from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .repositories import read_view, Repository, Snapshot
from .security import IdentityProvider, Principal
from .weather import as_of

bearer = HTTPBearer(scheme_name="bearerAuth", bearerFormat="JWT", auto_error=False)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    provider: IdentityProvider = request.app.state.identity_provider
    if credentials and len(request.headers.getlist("authorization")) == 1:
        principal = provider.authenticate(credentials.credentials)
        if principal:
            return principal
    raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})


User = Annotated[Principal, Depends(current_user)]


def require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(403)


def read_snapshot(request: Request) -> Snapshot:
    repository: Repository = request.app.state.repository
    try:
        data = read_view(repository, request.scope["route"].operation_id)
        engine = getattr(request.app.state, "allocator", None)
        if engine is None:
            return data
        now = engine.clock()
        return data.model_copy(update={"shelters": tuple(
            s.model_copy(update={"weather": as_of(s.weather, now, engine.settings.weather)})
            for s in data.shelters
        )})
    except OSError as exc:
        raise HTTPException(503) from exc


Data = Annotated[Snapshot, Depends(read_snapshot)]
