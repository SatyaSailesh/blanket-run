from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import FastAPI

from .allocation import Allocator
from .api import VERSION, router
from .dispatch_api import router as dispatch_router
from .config import Settings
from .delivery_api import router as delivery_router
from .errors import ApiCORS, error_response, register_errors
from .management import router as management_router
from .repositories import LocalRepository, Repository, WritableRepository
from .routing import JourneyCache, RoutingProvider, SimulatedRouting
from .security import IdentityProvider, LocalIdentityProvider


def create_app(
    settings: Settings | None = None,
    *,
    repository: Repository | None = None,
    identity_provider: IdentityProvider | None = None,
    routing_provider: RoutingProvider | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> FastAPI:
    settings = settings or Settings.load()
    development = settings.app_env == "development"
    if not development and isinstance(identity_provider, LocalIdentityProvider):
        raise ValueError("Local tokens are disabled outside development")
    if not development and isinstance(repository, WritableRepository):
        if identity_provider is None or routing_provider is None or isinstance(routing_provider, SimulatedRouting):
            raise ValueError("Explicit production identity and road routing providers required")
    app = FastAPI(
        title="Blanket Run API",
        version=VERSION,
        description="Synthetic local data. Authorize with a development JWT. Reuse the same "
                    "Idempotency-Key only when retrying the same action.",
        redirect_slashes=False,
        openapi_url="/openapi.json" if development else None,
    )
    if repository is None:
        if settings.repository_backend == "dynamodb":
            from .dynamo_access import development_repository

            repository = development_repository(settings)
        elif development:
            from backend.scripts.generate_dataset import generate
            from .sqlite_repository import SQLiteRepository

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

    @app.middleware("http")
    async def private_response(request, call_next):
        try:
            response = await call_next(request)
        except Exception:
            # Avoid sending an exception containing headers or request bodies
            # through the ASGI server's traceback logger.
            response = error_response(500)
        response.headers["Cache-Control"] = "no-store"
        return response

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
