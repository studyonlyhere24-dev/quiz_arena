import secrets
from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "QuizArena API"
    environment: Literal["development", "testing", "staging", "production"] = "development"
    debug: bool = False

    database_url: str = Field(
        default="",
        description="SQLAlchemy database URL (PostgreSQL in staging/production).",
    )

    jwt_secret_key: str = Field(
        default="",
        description="HMAC secret used to sign JWT access tokens (minimum 32 chars in production).",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=720, ge=5, le=10080)
    jwt_issuer: str = "quizarena-api"

    teacher_invite_code: str = ""

    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    )

    opentdb_base_url: str = "https://opentdb.com/api.php"
    opentdb_timeout_seconds: float = Field(default=5.0, gt=0.5, le=15.0)
    opentdb_cache_ttl_seconds: float = Field(default=300.0, ge=0.0, le=3600.0)

    max_import_bytes: int = Field(default=524288, ge=1024, le=5_242_880)
    max_import_rows: int = Field(default=500, ge=1, le=5000)

    # Optional Cloudinary storage for audio questions (never written to local disk)
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    cloudinary_url: str = ""
    cloudinary_audio_folder: str = "quizarena/audio"
    cloudinary_timeout_seconds: float = Field(default=15.0, gt=1.0, le=60.0)
    audio_max_bytes: int = Field(default=10_485_760, ge=1024, le=20_971_520)

    @field_validator("opentdb_base_url")
    @classmethod
    def validate_opentdb_url(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned != "https://opentdb.com/api.php":
            raise ValueError("OPENTDB_BASE_URL must strictly match https://opentdb.com/api.php")
        return cleaned

    @model_validator(mode="after")
    def ensure_runtime_secrets(self) -> "Settings":
        db_url = self.database_url.strip()
        if not db_url or "CHANGE_ME" in db_url:
            if self.environment in ("production", "staging"):
                raise ValueError(
                    "DATABASE_URL must be explicitly configured without placeholders "
                    "in staging/production."
                )
            # Credential-free local SQLite fallback for development/tests only.
            self.database_url = "sqlite:///./quizarena_dev.db"
        else:
            self.database_url = db_url

        cleaned = self.jwt_secret_key.strip()
        if not cleaned or cleaned.startswith("CHANGE_ME"):
            if self.environment in ("production", "staging"):
                raise ValueError(
                    "JWT_SECRET_KEY must be explicitly configured with a strong secret "
                    "in staging/production."
                )
            # Ephemeral per-process fallback for local development and tests only.
            self.jwt_secret_key = secrets.token_urlsafe(48)
        elif len(cleaned) < 32 and self.environment in ("production", "staging"):
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        else:
            self.jwt_secret_key = cleaned
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip().rstrip("/") for item in self.cors_origins.split(",")]
        return [origin for origin in origins if origin and origin != "*"]

    @property
    def cloudinary_credentials(self) -> tuple[str, str, str] | None:
        cloud_name = self.cloudinary_cloud_name.strip()
        api_key = self.cloudinary_api_key.strip()
        api_secret = self.cloudinary_api_secret.strip()
        if cloud_name and api_key and api_secret:
            return (cloud_name, api_key, api_secret)

        raw_url = self.cloudinary_url.strip()
        if raw_url.startswith("cloudinary://"):
            parsed = urlparse(raw_url)
            if parsed.hostname and parsed.username and parsed.password:
                return (parsed.hostname, parsed.username, parsed.password)
        return None


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
