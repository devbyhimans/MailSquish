"""User settings, pause/resume, 4-tier rules CRUD, Telegram link URL, and router health routes."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import DEFAULT_CATEGORY_PREFS
from app.deps import (
    get_app_settings,
    get_current_user,
    get_http_client,
    get_router,
    get_store,
    safe_user_response,
)
from app.schemas import (
    InterestsUpdateRequest,
    PauseRequest,
    ProviderHealth,
    SenderRuleCreate,
    SenderRuleOut,
    SettingsUpdateRequest,
)

router = APIRouter(prefix="/api", tags=["settings"])


@router.put("/settings")
async def update_settings(
    body: SettingsUpdateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store(request)
    updates: Dict[str, Any] = {}
    data = body.model_dump(exclude_unset=True)

    if "interests_prompt" in data and data["interests_prompt"] is not None:
        updates["interests_prompt"] = data["interests_prompt"]
    elif "interest_prompt" in data and data["interest_prompt"] is not None:
        updates["interests_prompt"] = data["interest_prompt"]

    for key in (
        "safe_mode",
        "work_domain",
        "keyword_boosters",
        "digest_enabled",
        "digest_hour",
        "user_timezone",
        "quiet_hours_enabled",
        "quiet_start_hour",
        "quiet_end_hour",
    ):
        if key in data:
            updates[key] = data[key]

    if "category_prefs" in data and data["category_prefs"] is not None:
        merged_prefs = {
            **DEFAULT_CATEGORY_PREFS,
            **(user.get("category_prefs") or {}),
            **data["category_prefs"],
        }
        updates["category_prefs"] = merged_prefs

    if "user_timezone" in updates and updates["user_timezone"]:
        try:
            ZoneInfo(str(updates["user_timezone"]))
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=400, detail="Invalid timezone identifier") from exc

    updated = await store.update_user_settings(user["id"], updates)
    return safe_user_response(updated)


@router.post("/pause")
async def pause_or_resume(
    body: PauseRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store(request)
    now_utc = datetime.now(timezone.utc)
    tz_name = str(user.get("user_timezone") or "Asia/Kolkata")
    try:
        tz: Any = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone.utc

    if body.mode == "resume":
        updated = await store.set_user_pause(user["id"], is_active=True, paused_until=None)
    elif body.mode == "indefinite":
        updated = await store.set_user_pause(user["id"], is_active=False, paused_until=None)
    elif body.mode == "1h":
        updated = await store.set_user_pause(
            user["id"], is_active=True, paused_until=now_utc + timedelta(hours=1)
        )
    else:
        local_now = now_utc.astimezone(tz)
        tomorrow_8am_local = (local_now + timedelta(days=1)).replace(
            hour=8, minute=0, second=0, microsecond=0
        )
        updated = await store.set_user_pause(
            user["id"],
            is_active=True,
            paused_until=tomorrow_8am_local.astimezone(timezone.utc),
        )
    return safe_user_response(updated)


@router.get("/settings/interests")
async def get_interests(
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str]:
    return {"interests_prompt": user.get("interests_prompt", "")}


@router.put("/settings/interests")
async def update_interests(
    body: InterestsUpdateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str]:
    store = get_store(request)
    updated = await store.update_user_interests(user["id"], body.interests_prompt)
    return {"interests_prompt": updated["interests_prompt"]}


@router.get("/rules", response_model=List[SenderRuleOut])
async def get_rules(
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> List[SenderRuleOut]:
    store = get_store(request)
    rules = await store.list_sender_rules(user["id"])
    return [SenderRuleOut(**r) for r in rules]


@router.post("/rules", response_model=SenderRuleOut)
async def add_rule(
    body: SenderRuleCreate,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> SenderRuleOut:
    store = get_store(request)
    rule = await store.upsert_sender_rule(
        user_id=user["id"],
        pattern=body.pattern,
        pattern_type=body.pattern_type,
        action=body.action,
        label=body.label,
    )
    return SenderRuleOut(**rule)


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: str,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, bool]:
    store = get_store(request)
    deleted = await store.delete_sender_rule(user["id"], rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"deleted": True}


@router.get("/telegram/link-url")
async def get_telegram_link_url(
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Generate a single-use Telegram deep-link URL (``https://t.me/<bot>?start=<token>``)."""
    cfg = get_app_settings(request)
    if not cfg.telegram_bot_token and not cfg.telegram_bot_username:
        raise HTTPException(
            status_code=503,
            detail="Telegram bot is not configured on this deployment.",
        )

    bot_username = cfg.telegram_bot_username.strip().lstrip("@")
    if not bot_username:
        cached_name = getattr(request.app.state, "telegram_bot_username", "")
        if cached_name:
            bot_username = cached_name
        elif cfg.telegram_bot_token:
            shared_client = get_http_client(request)
            owns_client = shared_client is None
            tc = shared_client or httpx.AsyncClient(timeout=8.0)
            try:
                resp = await tc.get(
                    f"https://api.telegram.org/bot{cfg.telegram_bot_token}/getMe"
                )
            finally:
                if owns_client:
                    await tc.aclose()
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail="Unable to fetch Telegram bot username.",
                )
            bot_username = str(resp.json().get("result", {}).get("username", ""))
            request.app.state.telegram_bot_username = bot_username

    if not bot_username:
        raise HTTPException(status_code=502, detail="Telegram bot username unavailable.")

    store = get_store(request)
    token = secrets.token_urlsafe(24)
    await store.save_telegram_link_token(token=token, user_id=user["id"], ttl_seconds=900)
    return {
        "url": f"https://t.me/{bot_username}?start={token}",
        "bot_username": bot_username,
        "expires_in_seconds": 900,
    }


@router.get("/router/health", response_model=List[ProviderHealth])
async def router_health(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[ProviderHealth]:
    llm_router = get_router(request)
    return await llm_router.get_health()
