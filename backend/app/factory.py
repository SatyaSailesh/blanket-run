from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import FastAPI

from .allocation import Allocator
from .api import VERSION, router
from .cognito import CognitoIdentityProvider
from .dispatch_api import router as dispatch_router
from .config import Settings
from .delivery_api import router as delivery_router
from .errors import ApiCORS, error_response, register_errors
from .management import router as management_router
from .repositories import LocalRepository, Repository, WritableRepository
from .routing import AmazonLocationRouting, JourneyCache, RoutingProvider, SimulatedRouting, limit_routes
from .security import DisabledIdentityProvider, IdentityProvider, LocalIdentityProvider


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
    if isinstance(identity_provider, LocalIdentityProvider) and settings.auth_mode != "local":
        raise ValueError("Local tokens require explicit local authentication")
    if not development and isinstance(repository, WritableRepository) and settings.auth_mode != "cognito":
        raise ValueError("Deployed applications require Cognito")
    if settings.auth_mode == "cognito":
        if identity_provider is not None or routing_provider is not None:
            raise ValueError("Cognito mode owns the identity and simulated routing providers")
        if not development and repository is None:
            raise ValueError("Use the dedicated Lambda handler with execution-role storage")
    if development and settings.routing_mode == "amazon_location" and routing_provider is None:
        routing_provider = AmazonLocationRouting.from_profile(
            settings.aws_profile, settings.aws_region, settings.aws_expected_account,
        )
    app = FastAPI(
        title="Blanket Run API",
        version=VERSION,
        description="Synthetic data. Authorize with a bearer access token. Reuse the same "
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
    if settings.auth_mode == "cognito":
        from .dynamo_repository import DynamoRepository

        if not isinstance(repository, DynamoRepository):
            raise ValueError("Cognito requires the DynamoDB Users directory")
        identity_provider = CognitoIdentityProvider(
            settings.aws_region, settings.cognito_user_pool_id, settings.cognito_client_id,
            settings.cognito_scope, repository.lookup,
        )
    elif identity_provider is None:
        identity_provider = (LocalIdentityProvider.from_settings(settings)
                             if settings.auth_mode == "local" else DisabledIdentityProvider())
    app.state.identity_provider = identity_provider

    @app.middleware("http")
    async def private_response(request, call_next):
        try:
            with limit_routes(settings.route_call_limit, 18, settings.route_candidate_limit):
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
        if isinstance(routing_provider, AmazonLocationRouting):
            routing_provider.prepare_offline_application(settings.route_calls_per_minute)
        journeys = JourneyCache(
            routing_provider, ttl=settings.route_cache_seconds if development else 0,
            simulate_on_outage=settings.routing_fallback == "simulated",
        )
        app.state.allocator = Allocator(settings, journeys, clock)
        app.include_router(management_router)
        app.include_router(dispatch_router)
        app.include_router(delivery_router)
    return app
