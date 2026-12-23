"""Settings, read from environment variables (and the repo-root .env in development)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # "dev" enables the dev login endpoint and the job-trigger endpoint. Never use in production.
    app_env: str = "dev"

    # SQLite for local development, Supabase Postgres in production:
    #   postgresql+asyncpg://postgres.<ref>:<password>@<host>:5432/postgres
    database_url: str = f"sqlite+aiosqlite:///{REPO_ROOT / 'data' / 'gymgate.db'}"

    # --- Auth ---
    # Supabase legacy JWT secret (HS256). In dev, any long random string; the dev login signs with it.
    jwt_secret: str = "dev-only-secret-change-me-dev-only-secret-change-me"
    # If set, tokens signed with Supabase's asymmetric keys are verified via the project's JWKS.
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    jwt_audience: str = "authenticated"

    # Dev login (only when app_env == "dev")
    dev_coach_email: str = "coach@gymgate.dev"
    dev_coach_password: str = "gymgate123"
    dev_device_key: str = "gg_dev_entrance_camera_key"

    # --- URLs ---
    # Where the web app is served; used in WhatsApp links (/pay/<token>, /plan/<token>, /report/<token>).
    public_web_url: str = "http://localhost:5173"
    # Where this API is reachable from browsers; used for signed file URLs.
    public_api_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Storage ---
    storage_backend: str = "local"  # local | supabase
    storage_bucket: str = "gymgate"
    local_storage_dir: str = str(REPO_ROOT / "data" / "storage")

    # --- Face engine (used for enrollment) ---
    face_engine: str = "opencv"  # opencv | dummy (dummy = fake embeddings for UI development only)
    face_models_dir: str = ""

    # --- WhatsApp ---
    notification_provider: str = "console"  # console | whatsapp
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v24.0"
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_template_language: str = "en"

    # --- Jobs ---
    enable_scheduler: bool = True

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
