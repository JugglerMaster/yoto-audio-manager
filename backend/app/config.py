from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# In the Docker deployment the .env is served from a bind-mounted config directory
# (config/.env -> /app/config/.env); the app writes it via the UI in place, atomically.
# Local dev keeps the plain .env at the repo root.
_ENV_FILE = "config/.env" if Path("config/.env").exists() else ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore")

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
    # Browser-based PKCE callback URL (must be HTTPS and registered in the Yoto dashboard).
    yoto_redirect_uri: str = ""
    yoto_login_base: str = "https://login.yotoplay.com"
    yoto_api_base: str = "https://api.yotoplay.com"
    yoto_audience: str = "https://api.yotoplay.com"
    yoto_scope: str = "user:content:manage offline_access family:devices:view family:devices:control family:devices:manage"
    yoto_transcode_timeout_seconds: int = 120
    yoto_transcode_poll_seconds: float = 1.0

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allow_origins.split(",") if o.strip()]


settings = Settings()
