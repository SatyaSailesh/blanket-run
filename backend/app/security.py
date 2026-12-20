"""Local JWTs are for synthetic development only."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

import jwt
from pydantic import BaseModel, Field, ValidationError

from .config import Settings

Role = Literal["admin", "centre", "shelter", "donor", "volunteer"]
ISSUER = "blanket-run-local"
AUDIENCE = "blanket-run-api"


class Principal(BaseModel):
    sub: str = Field(min_length=1)
    role: Role
    entity_id: str | None = Field(default=None, min_length=1, max_length=80)


class IdentityProvider(Protocol):
    def authenticate(self, token: str) -> Principal | None: ...


class DisabledIdentityProvider:
    """Serve public health and deny all protected operations until configured."""

    def authenticate(self, token: str) -> None:
        return None


@dataclass(frozen=True)
class LocalIdentityProvider:
    secret: str = field(repr=False)

    @classmethod
    def from_settings(cls, settings: Settings) -> "LocalIdentityProvider":
        key = settings.local_jwt_secret if (
            settings.app_env == "development" and settings.auth_mode == "local"
        ) else ""
        if key and len(key.encode()) < 32:
            raise ValueError("Use at least 32 random bytes for LOCAL_JWT_SECRET")
        return cls(key)

    def authenticate(self, token: str) -> Principal | None:
        if not self.secret or len(token) > 8192:
            return None
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=["HS256"],
                issuer=ISSUER,
                audience=AUDIENCE,
                options={"require": ["sub", "exp", "iat"]},
            )
            principal = Principal.model_validate(claims)
        except (jwt.InvalidTokenError, ValidationError, TypeError, ValueError, OverflowError):
            return None
        if principal.role in {"centre", "shelter", "volunteer"} and not principal.entity_id:
            return None
        return principal
