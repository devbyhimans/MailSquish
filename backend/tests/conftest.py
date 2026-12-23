"""Shared pytest fixtures for offline MailSquish test suite."""

from __future__ import annotations

import base64
import os

import pytest

from app.config import Settings
from app.db import InMemoryDemoStore


@pytest.fixture
def encryption_key_b64() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("utf-8")


@pytest.fixture
def test_settings(encryption_key_b64: str) -> Settings:
    return Settings(
        app_env="test",
        demo_mode=True,
        use_in_memory_demo_store=True,
        token_encryption_key=encryption_key_b64,
        cron_secret="",
        telegram_webhook_secret="",
        groq_api_key="test-groq-key",
        groq_base_url="https://api.groq.com/openai/v1",
        groq_model="openai/gpt-oss-20b",
        gemini_api_key="test-gemini-key",
        gemini_base_url="https://generativelanguage.googleapis.com/v1beta",
        gemini_model="gemini-3.5-flash-lite",
        cloudflare_account_id="test-cf-account",
        cloudflare_api_token="test-cf-token",
        cloudflare_base_url="https://api.cloudflare.com/client/v4",
        cf_model="@cf/meta/llama-3.2-3b-instruct",
        telegram_bot_token="test-tg-token",
        telegram_default_chat_id="123456",
        circuit_breaker_open_seconds=60,
        circuit_breaker_failure_threshold=3,
        worker_max_attempts=5,
        classification_archive_threshold=0.80,
    )


@pytest.fixture
def store() -> InMemoryDemoStore:
    return InMemoryDemoStore()
