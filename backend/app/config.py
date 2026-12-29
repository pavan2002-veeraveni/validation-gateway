from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


_ON_VERCEL = bool(os.getenv("VERCEL"))
_DEFAULT_DB_URL = (
    "sqlite:////tmp/validation_gateway.db"
    if _ON_VERCEL
    else "sqlite:///./validation_gateway.db"
)
_DEFAULT_QUARANTINE_DIR = "/tmp/quarantine" if _ON_VERCEL else "./quarantine"


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    database_url: str = os.getenv("DATABASE_URL", _DEFAULT_DB_URL)

    # Provider settings (API key read ONLY from environment)
    provider_mode: str = os.getenv("PROVIDER_MODE", "none")
    provider_api_base: str = os.getenv("PROVIDER_API_BASE", "https://api.openai.com/v1")
    provider_api_key: str = os.getenv("PROVIDER_API_KEY", "")
    provider_model: str = os.getenv("PROVIDER_MODEL", "gpt-4o-mini")

    # Guardrails
    max_input_bytes: int = int(os.getenv("MAX_INPUT_BYTES", "16384"))
    max_estimated_tokens: int = int(os.getenv("MAX_ESTIMATED_TOKENS", "2000"))
    provider_timeout_seconds: float = float(os.getenv("PROVIDER_TIMEOUT_SECONDS", "5.0"))
    max_provider_retries: int = int(os.getenv("MAX_PROVIDER_RETRIES", "3"))
    retry_base_delay_seconds: float = float(os.getenv("RETRY_BASE_DELAY_SECONDS", "0.25"))
    retry_max_delay_seconds: float = float(os.getenv("RETRY_MAX_DELAY_SECONDS", "2.0"))
    max_workflow_steps: int = int(os.getenv("MAX_WORKFLOW_STEPS", "5"))

    # Quarantine
    quarantine_dir: Path = Path(os.getenv("QUARANTINE_DIR", _DEFAULT_QUARANTINE_DIR))
    quarantine_retention_days: int = int(os.getenv("QUARANTINE_RETENTION_DAYS", "14"))
    quarantine_access_token: str = os.getenv("QUARANTINE_ACCESS_TOKEN", "")

    # Deployment / Static SPA serving
    cors_origins: str = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    static_dir: str = os.getenv("STATIC_DIR", "")


def get_settings() -> Settings:
    return Settings()
