from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Safe Phishing Simulation Platform"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://simulator:simulator@postgres:5432/simulator"
    redis_url: str = "redis://redis:6379/0"

    app_secret_key: str = Field("change-this-in-production", min_length=16)
    jwt_issuer: str = "safe-phishing-simulator"
    jwt_audience: str = "safe-phishing-simulator-admin"
    jwt_exp_minutes: int = 60
    session_cookie_name: str = "sim_admin_session"
    secure_cookies: bool = False

    frontend_app_url: str = "http://localhost:8080"
    api_public_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173,http://127.0.0.1:8080"

    allowed_admin_emails: str = ""
    allowed_admin_domains: str = ""
    bootstrap_admin_email: str = "admin@example.test"
    bootstrap_admin_password: str = "ChangeMe!123456"

    entra_enabled: bool = False
    entra_tenant_id: str = "common"
    entra_client_id: str = ""
    entra_client_secret: str = ""

    google_enabled: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""

    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "security-awareness@example.test"
    smtp_use_tls: bool = True

    graph_enabled: bool = False
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""
    graph_sender: str = ""

    target_event_rate_limit_per_minute: int = 60
    admin_rate_limit_per_minute: int = 120
    webhook_timeout_seconds: float = 5.0
    data_retention_days: int = 180

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_admin_email_list(self) -> set[str]:
        return {item.strip().lower() for item in self.allowed_admin_emails.split(",") if item.strip()}

    @property
    def allowed_admin_domain_list(self) -> set[str]:
        return {item.strip().lower().lstrip("@") for item in self.allowed_admin_domains.split(",") if item.strip()}

    def oidc_provider(self, provider: str) -> dict[str, str]:
        if provider == "entra" and self.entra_enabled:
            return {
                "name": "entra",
                "client_id": self.entra_client_id,
                "client_secret": self.entra_client_secret,
                "authority": f"https://login.microsoftonline.com/{self.entra_tenant_id}/v2.0",
                "scope": "openid email profile"
            }
        if provider == "google" and self.google_enabled:
            return {
                "name": "google",
                "client_id": self.google_client_id,
                "client_secret": self.google_client_secret,
                "authority": "https://accounts.google.com",
                "scope": "openid email profile"
            }
        raise ValueError(f"OIDC provider is not enabled: {provider}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
