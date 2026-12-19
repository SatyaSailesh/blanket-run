from fastapi import FastAPI

from .api import VERSION, router
from .config import Settings
from .errors import ApiCORS, register_errors
from .repositories import LocalRepository, Repository
from .security import IdentityProvider, LocalIdentityProvider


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
        description="Phase 1. Read-only synthetic fixtures. Authorize with a local development JWT.",
        redirect_slashes=False,
    )
    app.state.repository = repository if repository is not None else LocalRepository()
    app.state.identity_provider = (
        identity_provider
        if identity_provider is not None
        else LocalIdentityProvider.from_settings(settings)
    )
    app.add_middleware(
        ApiCORS,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_errors(app)
    app.include_router(router)
    return app


app = create_app()
