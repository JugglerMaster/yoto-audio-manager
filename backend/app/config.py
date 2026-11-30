from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_env: str = "dev"
    app_secret: str = "change-me"
    database_url: str = "sqlite:///./data/app.db"
    data_dir: Path = Path("./data")
    audio_dir: Path = Path("./data/audio")
    allow_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    ui_password: str = ""
    mcp_bearer_token: str = "change-me-mcp"
    helper_bearer_token: str = "change-me-helper"

    local_compute_enabled: bool = False
    local_compute_whisper_profile: str = "small"
    local_compute_threads: int = 2
    local_compute_max_concurrent_jobs: int = 1

    yoto_client_id: str = ""
    yoto_client_secret: str = ""
    yoto_redirect_uri: str = "http://127.0.0.1:8787/callback"
    yoto_login_base: str = "https://login.yotoplay.com"
    yoto_api_base: str = "https://api.yotoplay.com"
    yoto_audience: str = "https://api.yotoplay.com"
    yoto_scope: str = "user:content:manage offline_access"
    yoto_transcode_timeout_seconds: int = 120
    yoto_transcode_poll_seconds: float = 1.0

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allow_origins.split(",") if o.strip()]


settings = Settings()
