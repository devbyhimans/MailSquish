"""Pub/Sub Gmail push webhook and hardened Telegram webhook routes."""

from __future__ import annotations

import base64
import json
import logging
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.deps import (
    get_app_settings,
    get_http_client,
    get_store,
    notify_worker,
    verify_telegram_secret,
)
from app.gmail_client import GmailAPIError, GmailClient, get_valid_access_token
from app.schemas import GmailWebhookPayload, TelegramWebhookPayload
from app.security import OIDCVerificationError, verify_pubsub_oidc
from app.telegram import handle_telegram_callback

logger = logging.getLogger("mailsquish.webhooks")
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

MAX_DIRTY_SYNC_PASSES = 3


@router.post("/gmail")
async def gmail_webhook(
    payload: GmailWebhookPayload,
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    cfg = get_app_settings(request)
    store = get_store(request)

    try:
        await verify_pubsub_oidc(
            authorization,
            cfg,
            http_client=get_http_client(request),
        )
    except OIDCVerificationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    try:
        raw = payload.message.data
        padded = raw + "=" * (-len(raw) % 4)
        event_data = json.loads(
            base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid Pub/Sub data: {exc}") from exc

    email_address = event_data.get("emailAddress")
    history_id = str(event_data.get("historyId", ""))
    if not email_address:
        raise HTTPException(status_code=400, detail="Missing emailAddress in Pub/Sub payload")

    user = await store.get_user_by_email(email_address)
    if user is None:
        return {"status": "ignored", "reason": "unknown_user", "email": email_address}

    explicit_message_ids: Optional[List[str]] = event_data.get("messageIds")
    if explicit_message_ids is not None:
        inserted = await store.enqueue_batch_and_update_cursor(
            user_id=user["id"],
            message_ids=explicit_message_ids,
            new_history_id=history_id or user.get("last_history_id"),
            max_attempts=cfg.worker_max_attempts,
        )
        if inserted > 0:
            notify_worker(request)
        return {
            "status": "accepted",
            "enqueued": inserted,
            "used_fallback": False,
            "history_id": history_id,
        }

    lock_token = await store.acquire_sync_lock(user["id"], ttl_seconds=20)
    if not lock_token:
        # Mark dirty so the active lock holder runs another history.list pass (no burst drops)
        mark_dirty = getattr(store, "mark_sync_dirty", None)
        if mark_dirty is not None:
            await mark_dirty(user["id"], ttl_seconds=60)
        return {"status": "coalesced", "reason": "sync_lock_held"}

    gmail_client: Optional[GmailClient] = None
    total_inserted = 0
    used_fallback = False
    latest_cursor = history_id or user.get("last_history_id") or ""
    shared_client = get_http_client(request)
    try:
        if not user.get("oauth_token_enc"):
            return {"status": "ignored", "reason": "no_oauth_token"}

        access_token = await get_valid_access_token(
            user=user, store=store, settings=cfg, http_client=shared_client
        )
        factory = getattr(request.app.state, "gmail_client_factory", GmailClient)
        gmail_client = factory(access_token)

        current_cursor = user.get("last_history_id")
        consume_dirty = getattr(store, "consume_sync_dirty", None)

        for _ in range(MAX_DIRTY_SYNC_PASSES):
            try:
                message_ids, new_cursor, pass_fallback = (
                    await gmail_client.fetch_incremental_message_ids(
                        start_history_id=current_cursor,
                        fallback_history_id=history_id or None,
                    )
                )
            except GmailAPIError as api_exc:
                if api_exc.status_code != 401:
                    raise
                await gmail_client.aclose()
                access_token = await get_valid_access_token(
                    user=user,
                    store=store,
                    settings=cfg,
                    force_refresh=True,
                    http_client=shared_client,
                )
                gmail_client = factory(access_token)
                message_ids, new_cursor, pass_fallback = (
                    await gmail_client.fetch_incremental_message_ids(
                        start_history_id=current_cursor,
                        fallback_history_id=history_id or None,
                    )
                )

            inserted = await store.enqueue_batch_and_update_cursor(
                user_id=user["id"],
                message_ids=message_ids,
                new_history_id=new_cursor,
                max_attempts=cfg.worker_max_attempts,
            )
            total_inserted += inserted
            used_fallback = used_fallback or pass_fallback
            latest_cursor = new_cursor
            current_cursor = new_cursor

            if consume_dirty is None or not await consume_dirty(user["id"]):
                break

        if total_inserted > 0:
            notify_worker(request)
        return {
            "status": "accepted",
            "enqueued": total_inserted,
            "used_fallback": used_fallback,
            "history_id": latest_cursor,
        }
    finally:
        if gmail_client is not None:
            await gmail_client.aclose()
        await store.release_sync_lock(user["id"], lock_token)


@router.post("/telegram", dependencies=[Depends(verify_telegram_secret)])
async def telegram_webhook(
    payload: TelegramWebhookPayload,
    request: Request,
) -> Dict[str, Any]:
    cfg = get_app_settings(request)
    store = get_store(request)
    frontend_url = cfg.frontend_url.rstrip("/")

    # Handle /start <single-use-token> ONLY (no raw email takeover allowed)
    if payload.message:
        chat = payload.message.get("chat") or {}
        chat_id = chat.get("id")
        text = str(payload.message.get("text") or "").strip()
        if chat_id is not None and text.startswith("/start"):
            parts = text.split(None, 1)
            linked_email: Optional[str] = None
            reply_text = (
                f"To connect your Telegram alerts securely, open {frontend_url} "
                "→ Settings → Link Telegram."
            )
            if len(parts) == 2:
                token_arg = parts[1].strip()
                # Reject email-like args explicitly (single-use tokens only)
                if token_arg and "@" not in token_arg:
                    linked_user_id = await store.consume_telegram_link_token(token_arg)
                    if linked_user_id:
                        target_user = await store.get_user_by_id(linked_user_id)
                        if target_user:
                            await store.update_user_telegram_chat_id(
                                target_user["id"], str(chat_id)
                            )
                            linked_email = target_user["email"]
                            reply_text = (
                                f"All set! Important emails for *{linked_email}* "
                                "will arrive here with your Daily Brief."
                            )
                        else:
                            reply_text = (
                                f"That link expired. Open {frontend_url} → Settings → Link Telegram."
                            )
                    else:
                        reply_text = (
                            "That link expired or was already used. "
                            f"Tap Link Telegram again inside {frontend_url}."
                        )

            if cfg.telegram_bot_token:
                shared_client = get_http_client(request)
                owns_client = shared_client is None
                tc = shared_client or httpx.AsyncClient(timeout=8.0)
                try:
                    await tc.post(
                        f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage",
                        json={
                            "chat_id": str(chat_id),
                            "text": reply_text,
                            "parse_mode": "Markdown",
                        },
                    )
                except httpx.HTTPError as exc:
                    logger.warning("Failed to send Telegram /start reply: %s", exc)
                finally:
                    if owns_client:
                        await tc.aclose()

            return {"ok": True, "linked": bool(linked_email), "email": linked_email}

    if payload.callback_query is None:
        return {"ok": True, "ignored": True}

    cb_msg = payload.callback_query.message or {}
    cb_chat = cb_msg.get("chat") or {}
    cb_chat_id = cb_chat.get("id")
    return await handle_telegram_callback(
        payload.callback_query.data,
        store=store,
        chat_id=str(cb_chat_id) if cb_chat_id is not None else None,
    )
