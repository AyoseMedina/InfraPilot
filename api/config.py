"""Application settings for InfraPilot.

Settings are read from environment variables so that no secret ever needs to be
committed to the repository (see ``.env.example``).
"""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import BaseModel, Field

TRUE_VALUES = {"1", "true", "yes", "on"}


def _str(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or value == "" else value


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in TRUE_VALUES


def _int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _list(name: str, default: list[str]) -> list[str]:
    value = os.getenv(name)
    if value is None or value == "":
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseModel):
    """Runtime configuration, built from the process environment."""

    # --- Application -----------------------------------------------------
    app_name: str = "InfraPilot"
    app_version: str = "0.5.0"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # --- Database --------------------------------------------------------
    database_url: str = "sqlite:///./infrapilot.db"
    db_echo: bool = False

    # --- Security --------------------------------------------------------
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    bootstrap_admin: bool = True
    default_admin_username: str = "admin"
    default_admin_password: str = "admin"
    default_admin_email: str = "admin@infrapilot.local"

    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    # --- Rate limiting (in-process, no external dependency) --------------
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 300
    rate_limit_window_seconds: int = 60

    # --- Alerting thresholds ---------------------------------------------
    cpu_threshold: float = 90.0
    cpu_sustained_minutes: int = 5
    memory_threshold: float = 90.0
    disk_threshold: float = 85.0
    offline_after_seconds: int = 120

    # --- Background scheduler --------------------------------------------
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = 30
    metric_retention_days: int = 30

    # --- Optional integrations -------------------------------------------
    redis_url: str = ""

    # --- Testing ----------------------------------------------------------
    testing: bool = False

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


def build_settings() -> Settings:
    """Create a :class:`Settings` instance from the current environment."""
    return Settings(
        app_name=_str("INFRAPILOT_APP_NAME", "InfraPilot"),
        app_version=_str("INFRAPILOT_APP_VERSION", "0.5.0"),
        environment=_str("INFRAPILOT_ENV", "development"),
        debug=_bool("INFRAPILOT_DEBUG", False),
        api_prefix=_str("INFRAPILOT_API_PREFIX", "/api/v1"),
        database_url=_str("INFRAPILOT_DATABASE_URL", "sqlite:///./infrapilot.db"),
        db_echo=_bool("INFRAPILOT_DB_ECHO", False),
        jwt_secret_key=_str("INFRAPILOT_JWT_SECRET", "change-me-in-production"),
        jwt_algorithm=_str("INFRAPILOT_JWT_ALGORITHM", "HS256"),
        access_token_expire_minutes=_int("INFRAPILOT_ACCESS_TOKEN_MINUTES", 30),
        refresh_token_expire_days=_int("INFRAPILOT_REFRESH_TOKEN_DAYS", 7),
        bootstrap_admin=_bool("INFRAPILOT_BOOTSTRAP_ADMIN", True),
        default_admin_username=_str("INFRAPILOT_ADMIN_USERNAME", "admin"),
        default_admin_password=_str("INFRAPILOT_ADMIN_PASSWORD", "admin"),
        default_admin_email=_str("INFRAPILOT_ADMIN_EMAIL", "admin@infrapilot.local"),
        cors_origins=_list("INFRAPILOT_CORS_ORIGINS", ["*"]),
        rate_limit_enabled=_bool("INFRAPILOT_RATE_LIMIT_ENABLED", True),
        rate_limit_requests=_int("INFRAPILOT_RATE_LIMIT_REQUESTS", 300),
        rate_limit_window_seconds=_int("INFRAPILOT_RATE_LIMIT_WINDOW", 60),
        cpu_threshold=_float("INFRAPILOT_CPU_THRESHOLD", 90.0),
        cpu_sustained_minutes=_int("INFRAPILOT_CPU_SUSTAINED_MINUTES", 5),
        memory_threshold=_float("INFRAPILOT_MEMORY_THRESHOLD", 90.0),
        disk_threshold=_float("INFRAPILOT_DISK_THRESHOLD", 85.0),
        offline_after_seconds=_int("INFRAPILOT_OFFLINE_AFTER_SECONDS", 120),
        scheduler_enabled=_bool("INFRAPILOT_SCHEDULER_ENABLED", True),
        scheduler_interval_seconds=_int("INFRAPILOT_SCHEDULER_INTERVAL", 30),
        metric_retention_days=_int("INFRAPILOT_METRIC_RETENTION_DAYS", 30),
        redis_url=_str("INFRAPILOT_REDIS_URL", ""),
        testing=_bool("INFRAPILOT_TESTING", False),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return build_settings()


def reload_settings() -> Settings:
    """Rebuild settings from the environment (used by tests and scripts)."""
    get_settings.cache_clear()
    return get_settings()
