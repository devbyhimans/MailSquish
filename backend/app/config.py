"""Application configuration loaded strictly from environment variables."""

from __future__ import annotations

import base64
import os
import secrets
from functools import lru_cache
from typing import List, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_EPHEMERAL_DEMO_KEY: bytes = os.urandom(32)
_EPHEMERAL_DEMO_SESSION_SECRET: str = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Typed environment settings for MailSquish.

    No API keys or LLM model names are hardcoded in source logic;
    model IDs must be supplied via environment variables (.env / .env.local).
    """

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local", "../.env", "../.env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime
    app_env: str = "development"
    demo_mode: bool = True
    log_level: str = "INFO"
    frontend_url: str = "http://localhost:3000"
    allowed_origins: str = "http://localhost:3000"

    # Signed HttpOnly session cookies
    session_secret: str = ""
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Storage (Neon Postgres provides DATABASE_URL [pooled] and DATABASE_URL_UNPOOLED [direct])
    database_url: str = "postgresql://mailsquish:mailsquish@localhost:5432/mailsquish"
    database_url_unpooled: str = ""
    neon_branch: str = ""
    neon_branch_id: str = ""
    redis_url: str = "redis://localhost:6379/0"
    use_in_memory_demo_store: bool = False

    # Security
    token_encryption_key: str = ""
    cron_secret: str = ""

    # Google OAuth & Pub/Sub
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"
    google_pubsub_topic: str = ""
    google_pubsub_audience: str = ""
    google_pubsub_service_account: str = ""

    # LLM Router (model IDs come from env)
    llm_timeout_seconds: float = 12.0
    circuit_breaker_open_seconds: int = 60
    circuit_breaker_failure_threshold: int = 3

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = ""

    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = ""

    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_base_url: str = "https://api.cloudflare.com/client/v4"
    cf_model: str = ""

    # Telegram
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    telegram_webhook_secret: str = ""
    telegram_default_chat_id: str = ""

    # Worker tuning
    run_embedded_worker: bool = False
    worker_concurrency: int = 4
    worker_poll_interval_seconds: float = 0.25
    worker_idle_poll_seconds: float = 30.0
    worker_max_attempts: int = 5
    worker_stale_job_seconds: int = 300
    classification_archive_threshold: float = 0.80

    # Rate limiting (Redis sliding window)
    api_rate_limit_per_minute: int = 60
    preview_rate_limit_per_minute: int = 10
    auth_rate_limit_per_minute: int = 20

    @property
    def cors_origins(self) -> List[str]:
        """Explicit CORS origin allowlist (never returns '*' when credentials are enabled)."""
        origins: List[str] = []
        for raw in self.allowed_origins.split(","):
            item = raw.strip().rstrip("/")
            if item and item != "*" and item not in origins:
                origins.append(item)
        fe = self.frontend_url.strip().rstrip("/")
        if fe and fe != "*" and fe not in origins:
            origins.append(fe)
        return origins

    def resolved_encryption_key(self) -> bytes:
        """Return a 32-byte AES-256 key decoded from TOKEN_ENCRYPTION_KEY.

        In production (DEMO_MODE=false), raises if TOKEN_ENCRYPTION_KEY is missing.
        In DEMO_MODE=true, uses an ephemeral process key if unset.
        """
        raw = self.token_encryption_key.strip()
        if not raw:
            if not self.demo_mode:
                raise RuntimeError(
                    "TOKEN_ENCRYPTION_KEY must be set when DEMO_MODE=false"
                )
            return _EPHEMERAL_DEMO_KEY
        padded = raw + "=" * (-len(raw) % 4)
        key = base64.urlsafe_b64decode(padded.encode("utf-8"))
        if len(key) != 32:
            raise ValueError(
                f"TOKEN_ENCRYPTION_KEY must decode to exactly 32 bytes (got {len(key)})"
            )
        return key

    def resolved_session_secret(self) -> str:
        """Return signing secret for HttpOnly session cookies.

        In production (DEMO_MODE=false), raises if SESSION_SECRET is missing.
        In DEMO_MODE=true, uses an ephemeral process secret if unset.
        """
        raw = self.session_secret.strip()
        if not raw:
            if not self.demo_mode:
                raise RuntimeError(
                    "SESSION_SECRET must be set when DEMO_MODE=false"
                )
            return _EPHEMERAL_DEMO_SESSION_SECRET
        return raw

    def validate_production_secrets(self) -> None:
        """Fail closed at startup if required production secrets are missing."""
        if self.demo_mode:
            return
        missing: List[str] = []
        if not self.token_encryption_key.strip():
            missing.append("TOKEN_ENCRYPTION_KEY")
        else:
            # Also validate exact 32-byte key length at startup
            self.resolved_encryption_key()
        if not self.session_secret.strip():
            missing.append("SESSION_SECRET")
        if not self.cron_secret.strip():
            missing.append("CRON_SECRET")
        if self.telegram_bot_token.strip() and not self.telegram_webhook_secret.strip():
            missing.append("TELEGRAM_WEBHOOK_SECRET")
        if missing:
            raise RuntimeError(
                "Missing required production secrets when DEMO_MODE=false: "
                + ", ".join(missing)
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
