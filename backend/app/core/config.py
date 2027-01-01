from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repo-root .env regardless of which directory commands run from.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    app_name: str = "XeroNoise API"
    app_env: str = "development"
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    supabase_jwt_secret: str
    storage_bucket: str = "xeronoise-files"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        extra="ignore",
    )


settings = Settings()
