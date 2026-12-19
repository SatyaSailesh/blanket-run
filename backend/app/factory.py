from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import FastAPI

from backend.scripts.generate_dataset import generate

from .allocation import Allocator
from .api import VERSION, router
from .dispatch_api import router as dispatch_router
from .config import Settings
from .delivery_api import router as delivery_router
from .errors import ApiCORS, register_errors
from .management import router as management_router
from .repositories import LocalRepository, Repository, WritableRepository
from .routing import JourneyCache, RoutingProvider, SimulatedRouting
from .security import IdentityProvider, LocalIdentityProvider
from .sqlite_repository import SQLiteRepository


def create_app(
    settings: Settings | None = None,
    *,
    repository: Repository | None = None,
    identity_provider: IdentityProvider | None = None,
    routing_provider: RoutingProvider | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> FastAPI:
    settings = settings or Settings.load()
    app = FastAPI(
        title="Blanket Run API",
        version=VERSION,
        description="Synthetic local data. Authorize with a development JWT. Reuse the same "
                    "Idempotency-Key only when retrying the same action.",
        redirect_slashes=False,
    )
    if repository is None:
        if settings.app_env == "development":
            repository = SQLiteRepository(settings.database_path)
            repository.initialize(generate)
        else:
            # Never seed a persistent database implicitly outside local development.
            repository = LocalRepository()
    app.state.repository = repository
    app.state.identity_provider = (
        identity_provider
        if identity_provider is not None
        else LocalIdentityProvider.from_settings(settings)
    )
    app.add_middleware(
        ApiCORS,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"] if isinstance(repository, WritableRepository) else ["GET"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    register_errors(app)
    app.include_router(router)
    if isinstance(repository, WritableRepository):
        if routing_provider is None:
            if settings.routing_mode != "simulated":
                raise ValueError("Inject an authorized Amazon Location provider explicitly")
            routing_provider = SimulatedRouting()
        app.state.allocator = Allocator(settings, JourneyCache(routing_provider), clock)
        app.include_router(management_router)
        app.include_router(dispatch_router)
        app.include_router(delivery_router)
    return app
