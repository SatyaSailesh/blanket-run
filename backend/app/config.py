import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .priority import PriorityPolicy

BACKEND = Path(__file__).resolve().parents[1]
LOCAL_FRONTEND_ORIGIN = "http://localhost:5173"
FIXTURES = BACKEND.parent / "docs" / "mock-data" / "responses.json"


def synthetic_prefix(value: str) -> bool:
    return len(value) <= 61 and re.fullmatch(r"[a-z][a-z0-9-]+-synthetic", value) is not None


def cognito_issuer(region: str, pool: str, client: str, scope: str) -> str:
    if (not re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+", region)
            or not re.fullmatch(re.escape(region) + r"_[A-Za-z0-9]+", pool)
            or not re.fullmatch(r"[A-Za-z0-9]{1,128}", client)
            or scope != "blanket-run/access"):
        raise ValueError("Invalid regional Cognito pool, client or API scope")
    return f"https://cognito-idp.{region}.amazonaws.com/{pool}"


class WeatherPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    ttl_seconds: int = Field(default=1800, gt=0)
    max_age_seconds: int = Field(default=21600, gt=0)
    timeout_seconds: float = Field(default=3, gt=0, le=15)
    attempts: int = Field(default=2, ge=1, le=3)
    alert_c: float = 5.0

    @model_validator(mode="after")
    def check_window(self):
        if self.max_age_seconds < self.ttl_seconds:
            raise ValueError("Maximum age must cover the freshness window")
        return self


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    data_mode: str = "synthetic"
    cors_origins: tuple[str, ...] = (LOCAL_FRONTEND_ORIGIN,)
    auth_mode: str = "disabled"
    local_jwt_secret: str = field(default="", repr=False)
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    cognito_scope: str = ""
    database_path: Path = BACKEND / ".local" / "blanket-run.sqlite3"
    priority: PriorityPolicy = field(default_factory=PriorityPolicy)
    weather: WeatherPolicy = field(default_factory=WeatherPolicy)
    plan_seconds: int = 300
    reservation_seconds: int = 900
    routing_mode: str = "simulated"
    routing_fallback: str = "disabled"
    route_call_limit: int = 50
    route_candidate_limit: int = 64
    route_calls_per_minute: int = 120
    route_cache_seconds: int = 120
    repository_backend: str = "sqlite"
    aws_profile: str = ""
    aws_region: str = ""
    aws_expected_account: str = field(default="", repr=False)
    table_prefix: str = ""

    def __post_init__(self) -> None:
        if self.auth_mode not in {"disabled", "local", "cognito"}:
            raise ValueError("AUTH_MODE must be disabled, local or cognito")
        if self.auth_mode == "local":
            if self.app_env != "development" or len(self.local_jwt_secret.strip().encode()) < 32:
                raise ValueError("Local authentication requires development and a 32-byte secret")
            if self.cognito_user_pool_id or self.cognito_client_id or self.cognito_scope:
                raise ValueError("Do not mix Cognito configuration with local authentication")
        if self.auth_mode == "cognito":
            if self.local_jwt_secret or self.repository_backend != "dynamodb":
                raise ValueError("Cognito requires DynamoDB and no local signing secret")
            if self.routing_mode != "simulated":
                raise ValueError("Cognito rollout requires simulated routing")
            cognito_issuer(self.aws_region, self.cognito_user_pool_id, self.cognito_client_id, self.cognito_scope)
        if self.repository_backend not in {"sqlite", "dynamodb"}:
            raise ValueError("REPOSITORY_BACKEND must be sqlite or dynamodb")
        if self.plan_seconds <= 0 or self.reservation_seconds <= 0:
            raise ValueError("Plan and reservation lifetimes must be positive")
        if self.routing_mode not in {"simulated", "amazon_location"}:
            raise ValueError("Unsupported ROUTING_MODE")
        if self.routing_fallback not in {"disabled", "simulated"}:
            raise ValueError("Unsupported ROUTING_FALLBACK")
        if self.routing_fallback == "simulated" and (
            self.app_env != "development" or self.routing_mode != "amazon_location"
        ):
            raise ValueError("Simulated fallback requires development Amazon Location mode")
        if not 1 <= self.route_call_limit <= 100:
            raise ValueError("ROUTE_CALL_LIMIT must be 1 to 100")
        if not 1 <= self.route_candidate_limit <= 250:
            raise ValueError("ROUTE_CANDIDATE_LIMIT must be 1 to 250")
        if not 1 <= self.route_calls_per_minute <= 600:
            raise ValueError("ROUTE_CALLS_PER_MINUTE must be 1 to 600")
        if not 0 <= self.route_cache_seconds <= 120:
            raise ValueError("ROUTE_CACHE_SECONDS must be 0 to 120")
        if self.data_mode != "synthetic":
            raise ValueError("The local backend supports only DATA_MODE=synthetic")
        for origin in self.cors_origins:
            url = urlsplit(origin)
            # Accessing port also rejects malformed and out-of-range values.
            port = url.port
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or "*" in origin
                or port == 0 or any(c.isspace() for c in origin) or "\\" in origin
                or origin != f"{url.scheme}://{url.netloc}"
            ):
                raise ValueError("CORS_ORIGINS must contain exact HTTP(S) origins")

    @classmethod
    def load(cls, env_file: Path | None = BACKEND / ".env") -> "Settings":
        env = {**(dotenv_values(env_file) if env_file else {}), **os.environ}
        origins = env.get("CORS_ORIGINS", "http://localhost:5173") or ""
        if env.get("AUTH_MODE") == "local" and env.get("APP_ENV") != "development":
            raise ValueError("Set APP_ENV=development explicitly for local authentication")
        if env.get("COGNITO_CLIENT_SECRET"):
            raise ValueError("This application requires a public Cognito client")
        return cls(
            app_env=env.get("APP_ENV", "development"),
            data_mode=env.get("DATA_MODE", "synthetic"),
            cors_origins=tuple(origin.strip() for origin in origins.split(",")),
            local_jwt_secret=env.get("LOCAL_JWT_SECRET") or "",
            auth_mode=env.get("AUTH_MODE", "disabled"),
            cognito_user_pool_id=env.get("COGNITO_USER_POOL_ID") or "",
            cognito_client_id=env.get("COGNITO_CLIENT_ID") or "",
            cognito_scope=env.get("COGNITO_SCOPE") or "",
            database_path=BACKEND / (env.get("LOCAL_DB_PATH") or ".local/blanket-run.sqlite3"),
            priority=PriorityPolicy.model_validate_json(env.get("PRIORITY_POLICY") or "{}"),
            weather=WeatherPolicy.model_validate_json(env.get("WEATHER_POLICY") or "{}"),
            plan_seconds=int(env.get("PLAN_SECONDS", "300")),
            reservation_seconds=int(env.get("RESERVATION_SECONDS", "900")),
            routing_mode=env.get("ROUTING_MODE", "simulated"),
            routing_fallback=env.get("ROUTING_FALLBACK", "disabled"),
            route_call_limit=int(env.get("ROUTE_CALL_LIMIT", "50")),
            route_candidate_limit=int(env.get("ROUTE_CANDIDATE_LIMIT", "64")),
            route_calls_per_minute=int(env.get("ROUTE_CALLS_PER_MINUTE", "120")),
            route_cache_seconds=int(env.get("ROUTE_CACHE_SECONDS", "120")),
            repository_backend=env.get("REPOSITORY_BACKEND", "sqlite"),
            aws_profile=env.get("AWS_PROFILE", ""),
            aws_region=env.get("AWS_REGION", ""),
            aws_expected_account=env.get("AWS_EXPECTED_ACCOUNT_ID", ""),
            table_prefix=env.get("TABLE_PREFIX", ""),
        )
