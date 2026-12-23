"""Internal cron & admin endpoints (all strictly protected by X-Cron-Secret)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request

from app.deps import (
    get_app_settings,
    get_http_client,
    get_router,
    get_store,
    verify_cron_secret,
)
from app.gmail_client import (
    GmailAPIError,
    GmailClient,
    GmailInvalidGrantError,
    get_valid_access_token,
)
from app.telegram import TelegramNotifier
from app.worker import TriageWorker

router = APIRouter(tags=["cron"])


@router.post("/internal/cron/renew-watches", dependencies=[Depends(verify_cron_secret)])
async def renew_watches(request: Request) -> Dict[str, Any]:
    cfg = get_app_settings(request)
    store = get_store(request)
    shared_client = get_http_client(request)
    expiring_users = await store.get_expiring_watches(hours=48)
    renewed_ids: List[str] = []
    failed: List[Dict[str, str]] = []
    factory = getattr(request.app.state, "gmail_client_factory", GmailClient)

    for user in expiring_users:
        if not user.get("oauth_token_enc"):
            continue
        gmail_client: Optional[GmailClient] = None
        try:
            access_token = await get_valid_access_token(
                user=user, store=store, settings=cfg, http_client=shared_client
            )
            gmail_client = factory(access_token)
            try:
                new_hid, new_exp = await gmail_client.renew_watch(
                    cfg.google_pubsub_topic or "projects/demo/topics/gmail"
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
                new_hid, new_exp = await gmail_client.renew_watch(
                    cfg.google_pubsub_topic or "projects/demo/topics/gmail"
                )
            await store.update_user_watch_expiry(user["id"], new_exp, new_hid)
            renewed_ids.append(user["id"])
        except GmailInvalidGrantError as exc:
            mark_fn = getattr(store, "set_user_gmail_needs_reconnect", None)
            if mark_fn is not None:
                await mark_fn(user["id"], True)
            failed.append({"user_id": user["id"], "error": f"invalid_grant: {exc}"})
        except Exception as exc:
            failed.append({"user_id": user["id"], "error": str(exc)})
        finally:
            if gmail_client is not None:
                await gmail_client.aclose()

    return {
        "checked": len(expiring_users),
        "renewed": len(renewed_ids),
        "renewed_user_ids": renewed_ids,
        "failed": failed,
    }


@router.post("/internal/cron/drain-queue", dependencies=[Depends(verify_cron_secret)])
async def drain_queue(
    request: Request,
    max_jobs: int = Query(default=25, ge=1, le=100),
) -> Dict[str, Any]:
    """Reclaim stuck jobs and drain up to ``max_jobs`` pending jobs on demand."""
    cfg = get_app_settings(request)
    store = get_store(request)
    llm_router = get_router(request)
    notifier = getattr(request.app.state, "telegram_notifier", None)
    factory = getattr(request.app.state, "gmail_client_factory", GmailClient)

    reclaimed = 0
    reap_fn = getattr(store, "reclaim_stale_jobs", None)
    if reap_fn is not None:
        reclaimed = await reap_fn(cfg.worker_stale_job_seconds)

    worker = TriageWorker(
        store=store,
        llm_router=llm_router,
        settings=cfg,
        telegram_notifier=notifier,
        gmail_client_factory=factory,
        http_client=get_http_client(request),
    )
    processed = 0
    for _ in range(max_jobs):
        result = await worker.process_one()
        if result is None:
            break
        processed += 1

    return {"reclaimed": reclaimed, "drained": processed}


@router.post("/internal/cron/daily-digest", dependencies=[Depends(verify_cron_secret)])
async def send_daily_digests(
    request: Request,
    force: bool = Query(default=False),
) -> Dict[str, Any]:
    """Send calm Daily Brief summaries to users whose local hour matches ``digest_hour``."""
    store = get_store(request)
    notifier: Optional[TelegramNotifier] = getattr(
        request.app.state, "telegram_notifier", None
    )
    now_utc = datetime.now(timezone.utc)
    eligible = await store.get_digest_eligible_users()
    sent_user_ids: List[str] = []
    skipped = 0

    for user in eligible:
        tz_name = str(user.get("user_timezone") or "Asia/Kolkata")
        try:
            tz: Any = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            tz = timezone.utc

        local_hour = now_utc.astimezone(tz).hour
        if not force and local_hour != int(user.get("digest_hour", 19)):
            skipped += 1
            continue

        last_sent = user.get("last_digest_sent_at")
        if isinstance(last_sent, str):
            try:
                last_sent = datetime.fromisoformat(last_sent.replace("Z", "+00:00"))
            except ValueError:
                last_sent = None
        if last_sent is not None:
            if last_sent.tzinfo is None:
                last_sent = last_sent.replace(tzinfo=timezone.utc)
            if not force and (now_utc - last_sent) < timedelta(hours=20):
                skipped += 1
                continue

        since_dt = last_sent if last_sent is not None else now_utc - timedelta(hours=24)
        pending_rows = await store.get_pending_digest_emails(user["id"], since_dt=since_dt)
        updates = [
            r
            for r in pending_rows
            if r.get("bucket") == "interesting" or r.get("deferred_alert", False)
        ]
        cleaned_count = sum(1 for r in pending_rows if r.get("bucket") == "useless")

        if not updates and cleaned_count == 0:
            skipped += 1
            continue

        delivered = False
        if notifier is not None:
            delivered = await notifier.send_daily_digest(
                chat_id=user.get("telegram_chat_id"),
                updates=updates,
                cleaned_count=cleaned_count,
            )
        if delivered:
            await store.mark_emails_digested(
                user["id"], [r["id"] for r in pending_rows]
            )
            await store.update_last_digest_sent_at(user["id"], now_utc)
            sent_user_ids.append(user["id"])
        else:
            skipped += 1

    return {
        "checked": len(eligible),
        "sent": len(sent_user_ids),
        "skipped": skipped,
        "sent_user_ids": sent_user_ids,
    }


@router.post("/api/router/reset", dependencies=[Depends(verify_cron_secret)])
async def router_reset(request: Request) -> Dict[str, Any]:
    """Admin-only circuit breaker reset (protected strictly by X-Cron-Secret)."""
    store = get_store(request)
    llm_router = get_router(request)
    await store.reset_all_circuits()
    return {"ok": True, "providers": await llm_router.get_health()}
