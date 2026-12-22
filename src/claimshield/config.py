"""Typed fail-fast configuration via pydantic-settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings read strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="CLAIMSHIELD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = Field(default="development", pattern="^(development|staging|production|test)$")
    db_path: str = Field(default="data/claimshield.db", min_length=1)
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    pii_hmac_key: str = Field(
        default="dev-only-insecure-hmac-key-rotate-in-prod",
        min_length=16,
    )
    tariff_tolerance_pct: float = Field(default=2.0, ge=0.0, le=25.0)
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8000", "http://127.0.0.1:8000"]
    )
