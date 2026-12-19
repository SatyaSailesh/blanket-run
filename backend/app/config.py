import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND.parent / "docs" / "mock-data" / "responses.json"


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    data_mode: str = "synthetic"
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    local_jwt_secret: str = field(default="", repr=False)
    database_path: Path = BACKEND / ".local" / "blanket-run.sqlite3"

    def __post_init__(self) -> None:
        if self.data_mode != "synthetic":
            raise ValueError("The local backend supports only DATA_MODE=synthetic")
        for origin in self.cors_origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or "*" in origin
                or origin != f"{url.scheme}://{url.netloc}"
            ):
                raise ValueError("CORS_ORIGINS must contain exact HTTP(S) origins")

    @classmethod
    def load(cls, env_file: Path = BACKEND / ".env") -> "Settings":
        env = {**dotenv_values(env_file), **os.environ}
        origins = env.get("CORS_ORIGINS", "http://localhost:5173") or ""
        return cls(
            app_env=env.get("APP_ENV", "development"),
            data_mode=env.get("DATA_MODE", "synthetic"),
            cors_origins=tuple(origin.strip() for origin in origins.split(",")),
            local_jwt_secret=env.get("LOCAL_JWT_SECRET") or "",
            database_path=BACKEND / (env.get("LOCAL_DB_PATH") or ".local/blanket-run.sqlite3"),
        )
