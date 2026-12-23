"""Google OAuth 2.0 + signed HttpOnly session cookie routes."""

from __future__ import annotations

import hmac
import logging
import secrets
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse

from app.deps import (
    clear_session_cookie,
    client_ip,
    enforce_rate_limit,
    get_app_settings,
    get_current_user,
    get_http_client,
    get_store,
    safe_user_response,
    set_session_cookie,
)
from app.gmail_client import MAILSQUISH_CLEANED_LABEL, GmailClient
from app.security import (
    OAUTH_STATE_COOKIE_NAME,
    OAUTH_STATE_MAX_AGE_SECONDS,
    create_session_token,
    decrypt_token_dict,
    encrypt_token_dict,
)

logger = logging.getLogger("mailsquish.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_OAUTH_SCOPES = "openid email profile https://www.googleapis.com/auth/gmail.modify"


@router.get("/google")
async def auth_google(request: Request) -> RedirectResponse:
    cfg = get_app_settings(request)
    await enforce_rate_limit(request, "auth", client_ip(request), limit=cfg.auth_rate_limit_per_minute)
    if not cfg.google_client_id or not cfg.google_redirect_uri:
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured (set GOOGLE_CLIENT_ID and GOOGLE_REDIRECT_URI).",
        )
    state = secrets.token_urlsafe(32)
    params = {
        "client_id": cfg.google_client_id,
        "redirect_uri": cfg.google_redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_OAUTH_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    redirect_resp = RedirectResponse(
        url=f"{GOOGLE_AUTH_URL}?{urlencode(params)}",
        status_code=302,
    )
    redirect_resp.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=state,
        max_age=OAUTH_STATE_MAX_AGE_SECONDS,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
        path="/",
    )
    return redirect_resp


@router.get("/google/callback")
async def auth_google_callback(
    request: Request,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
) -> RedirectResponse:
    cfg = get_app_settings(request)
    store = get_store(request)
    await enforce_rate_limit(request, "auth", client_ip(request), limit=cfg.auth_rate_limit_per_minute)

    if error:
        raise HTTPException(status_code=400, detail=f"Google OAuth error: {error}")

    expected_state = request.cookies.get(OAUTH_STATE_COOKIE_NAME)
    if (
        not state
        or not expected_state
        or not hmac.compare_digest(state, expected_state)
    ):
        raise HTTPException(status_code=400, detail="Invalid or missing OAuth state")

    if not code:
        raise HTTPException(status_code=400, detail="Missing OAuth authorization code")

    if not cfg.google_client_id or not cfg.google_client_secret:
        raise HTTPException(status_code=503, detail="Google OAuth credentials are not configured.")

    shared_client = get_http_client(request)
    owns_client = shared_client is None
    client = shared_client or httpx.AsyncClient(timeout=10.0)
    try:
        tok_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": cfg.google_client_id,
                "client_secret": cfg.google_client_secret,
                "redirect_uri": cfg.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if tok_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to exchange Google OAuth code (HTTP {tok_resp.status_code})",
            )
        token_bundle = tok_resp.json()
        access_token = token_bundle.get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="Google token response missing access_token")

        profile_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if profile_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to fetch Google profile (HTTP {profile_resp.status_code})",
            )
        profile = profile_resp.json()
    finally:
        if owns_client:
            await client.aclose()

    email = str(profile.get("email", "")).strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="Google profile missing email")
    display_name = str(profile.get("name", "")).strip()

    key = cfg.resolved_encryption_key()
    # Preserve existing refresh_token if Google omits it on re-login
    existing_user = await store.get_user_by_email(email)
    if (
        not token_bundle.get("refresh_token")
        and existing_user is not None
        and existing_user.get("oauth_token_enc")
    ):
        try:
            old_bundle = decrypt_token_dict(bytes(existing_user["oauth_token_enc"]), key)
            if old_bundle.get("refresh_token"):
                token_bundle["refresh_token"] = old_bundle["refresh_token"]
        except Exception as exc:
            logger.warning("Could not preserve prior refresh_token for %s: %s", email, exc)

    token_bundle["expires_at"] = time.time() + int(token_bundle.get("expires_in", 3600))
    enc_blob = encrypt_token_dict(token_bundle, key)
    user = await store.create_user(
        email=email,
        display_name=display_name,
        oauth_token_enc=enc_blob,
    )
    # Clear reconnect notice on successful OAuth sign-in
    set_reconnect = getattr(store, "set_user_gmail_needs_reconnect", None)
    if set_reconnect is not None:
        await set_reconnect(user["id"], False)

    # Best-effort label setup & Gmail watch registration (never blocks login)
    factory = getattr(request.app.state, "gmail_client_factory", GmailClient)
    gmail_client: Optional[GmailClient] = None
    try:
        gmail_client = factory(access_token)
        await gmail_client.ensure_label(MAILSQUISH_CLEANED_LABEL)
        if cfg.google_pubsub_topic:
            new_hid, new_exp = await gmail_client.renew_watch(cfg.google_pubsub_topic)
            await store.update_user_watch_expiry(user["id"], new_exp, new_hid)
    except Exception as exc:
        logger.warning("Post-login Gmail setup skipped for %s: %s", email, exc)
    finally:
        if gmail_client is not None:
            await gmail_client.aclose()

    session_token = create_session_token(user["id"], user["email"], cfg)
    frontend_target = f"{cfg.frontend_url.rstrip('/')}/"
    resp = RedirectResponse(url=frontend_target, status_code=302)
    resp.delete_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
        path="/",
    )
    set_session_cookie(resp, session_token, cfg)
    return resp


@router.get("/me")
async def auth_me(
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return safe_user_response(user)


@router.post("/logout")
async def auth_logout(request: Request, response: Response) -> Dict[str, bool]:
    cfg = get_app_settings(request)
    clear_session_cookie(response, cfg)
    return {"ok": True}


@router.post("/demo-login")
async def auth_demo_login(request: Request, response: Response) -> Dict[str, Any]:
    cfg = get_app_settings(request)
    if not cfg.demo_mode:
        raise HTTPException(status_code=404, detail="Demo login is disabled")
    store = get_store(request)
    user = await store.ensure_demo_user()
    session_token = create_session_token(user["id"], user["email"], cfg)
    set_session_cookie(response, session_token, cfg)
    return {"ok": True, "user": safe_user_response(user)}
