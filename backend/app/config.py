"""Settings from environment variables, or from backend/.env (env vars win)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")

    database_url: str = "postgresql://pothole:pothole@localhost:5432/pothole"  # local Docker DB
    cors_origins: str = "http://localhost:5173"  # comma-separated list
    port: int = 4000
    jwt_secret: str = ""          # REQUIRED, >= 32 chars (no default on purpose). Checked in app/auth.py
    jwt_expire_min: int = 1440
    bcrypt_rounds: int = 12       # tests use 4 (faster); never lower in production

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
