"""Shared FastAPI dependencies, constant-time secret verification, rate limiting, and response helpers."""

from __future__ import annotations

import hmac
from typing import Any, Dict, Optional

import httpx
from fastapi import Header, HTTPException, Request, Response

from app.config import Settings, get_settings
from app.db import DEFAULT_CATEGORY_PREFS
from app.llm_router import LLMRouter
from app.security import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    SessionAuthError,
    verify_session_token,
)


def get_app_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", get_settings())


def get_store(request: Request) -> Any:
    return request.app.state.store


def get_router(request: Request) -> LLMRouter:
    return request.app.state.llm_router


def get_http_client(request: Request) -> Optional[httpx.AsyncClient]:
    return getattr(request.app.state, "http_client", None)


def notify_worker(request: Request) -> None:
    worker = getattr(request.app.state, "embedded_worker", None)
    if worker is not None:
        notify_fn = getattr(worker, "notify_new_job", None)
        if notify_fn is not None:
            notify_fn()


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def safe_user_response(user: Dict[str, Any]) -> Dict[str, Any]:
    """Serialize safe user fields without ever exposing raw or encrypted OAuth tokens."""
    watch_exp = user.get("watch_expires_at")
    paused_until = user.get("paused_until")
    last_digest = user.get("last_digest_sent_at")
    return {
        "id": str(user["id"]),
        "email": user["email"],
        "display_name": user.get("display_name", ""),
        "interests_prompt": user.get("interests_prompt", ""),
        "gmail_connected": bool(user.get("oauth_token_enc")),
        "gmail_needs_reconnect": bool(user.get("gmail_needs_reconnect", False)),
        "telegram_connected": bool(user.get("telegram_chat_id")),
        "watch_expires_at": watch_exp.isoformat() if hasattr(watch_exp, "isoformat") else watch_exp,
        "is_active": bool(user.get("is_active", True)),
        "safe_mode": bool(user.get("safe_mode", True)),
        "paused_until": paused_until.isoformat() if hasattr(paused_until, "isoformat") else paused_until,
        "work_domain": user.get("work_domain"),
        "category_prefs": {
            **DEFAULT_CATEGORY_PREFS,
            **(user.get("category_prefs") or {}),
        },
        "keyword_boosters": list(user.get("keyword_boosters") or []),
        "digest_enabled": bool(user.get("digest_enabled", True)),
        "digest_hour": int(user.get("digest_hour", 19)),
        "user_timezone": str(user.get("user_timezone") or "Asia/Kolkata"),
        "quiet_hours_enabled": bool(user.get("quiet_hours_enabled", False)),
        "quiet_start_hour": int(user.get("quiet_start_hour", 23)),
        "quiet_end_hour": int(user.get("quiet_end_hour", 8)),
        "last_digest_sent_at": (
            last_digest.isoformat() if hasattr(last_digest, "isoformat") else last_digest
        ),
    }


async def enforce_rate_limit(
    request: Request,
    bucket: str,
    identifier: str,
    limit: int,
    window_seconds: int = 60,
) -> None:
    store = get_store(request)
    check_fn = getattr(store, "check_rate_limit", None)
    if check_fn is None:
        return
    allowed, retry_after = await check_fn(f"{bucket}:{identifier}", limit, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please slow down and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


async def get_current_user(request: Request) -> Dict[str, Any]:
    """Strictly authenticate via signed HttpOnly session cookie and apply per-user rate limit."""
    cfg = get_app_settings(request)
    store = get_store(request)
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
    try:
        claims = verify_session_token(cookie_val, cfg)
    except SessionAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    user = await store.get_user_by_id(claims["user_id"])
    if user is None:
        raise HTTPException(status_code=401, detail="Session user no longer exists")

    await enforce_rate_limit(
        request, "api", str(user["id"]), limit=cfg.api_rate_limit_per_minute
    )
    return user


def verify_cron_secret(
    request: Request,
    x_cron_secret: Optional[str] = Header(default=None),
) -> None:
    """Fail-closed constant-time verification for internal cron & admin endpoints."""
    cfg = get_app_settings(request)
    if cfg.demo_mode and not cfg.cron_secret.strip():
        return
    expected = cfg.cron_secret.strip()
    if not expected or not hmac.compare_digest(x_cron_secret or "", expected):
        raise HTTPException(status_code=403, detail="Invalid cron secret")


def verify_telegram_secret(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(default=None),
) -> None:
    """Fail-closed constant-time verification for Telegram webhook secret header."""
    cfg = get_app_settings(request)
    if cfg.demo_mode and not cfg.telegram_webhook_secret.strip():
        return
    expected = cfg.telegram_webhook_secret.strip()
    if not expected or not hmac.compare_digest(x_telegram_bot_api_secret_token or "", expected):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
