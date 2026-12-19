from fastapi import FastAPI

from backend.scripts.generate_dataset import generate

from .api import VERSION, router
from .config import Settings
from .errors import ApiCORS, register_errors
from .management import router as management_router
from .repositories import LocalRepository, Repository, WritableRepository
from .security import IdentityProvider, LocalIdentityProvider
from .sqlite_repository import SQLiteRepository


def create_app(
    settings: Settings | None = None,
    *,
    repository: Repository | None = None,
    identity_provider: IdentityProvider | None = None,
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
        app.include_router(management_router)
    return app
