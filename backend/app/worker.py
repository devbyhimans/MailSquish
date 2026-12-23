"""Async durable queue worker: FOR UPDATE SKIP LOCKED, visibility reaper, event-driven wakeup, and DLQ."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any, Callable, Dict, Optional

import httpx

from app.config import Settings
from app.gmail_client import (
    GmailAPIError,
    GmailClient,
    GmailInvalidGrantError,
    GmailRateLimitError,
    get_valid_access_token,
)
from app.llm_router import AllProvidersUnavailableError, LLMRouter
from app.pipeline import process_email_pipeline
from app.schemas import EmailPayload
from app.telegram import TelegramNotifier

logger = logging.getLogger("mailsquish.worker")


def compute_backoff_seconds(attempt: int) -> float:
    """Exponential backoff with jitter: ``2^attempt * 30s`` + up to 20% jitter."""
    base = (2 ** max(1, attempt)) * 30.0
    jitter = random.uniform(0.0, base * 0.20)
    return base + jitter


class TriageWorker:
    """Async worker loop with event-driven wakeup, stale-job reaper, and tenant-safe job claims."""

    def __init__(
        self,
        store: Any,
        llm_router: LLMRouter,
        settings: Settings,
        telegram_notifier: Optional[TelegramNotifier] = None,
        gmail_client_factory: Optional[Callable[[str], GmailClient]] = None,
        message_fetcher: Optional[Callable[[Dict[str, Any], Dict[str, Any]], Any]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.store = store
        self.llm_router = llm_router
        self.settings = settings
        self.telegram_notifier = telegram_notifier
        self.gmail_client_factory = gmail_client_factory or (lambda token: GmailClient(token, http_client=http_client))
        self.message_fetcher = message_fetcher
        self._http_client = http_client
        self._stop_event = asyncio.Event()
        self._wake_event = asyncio.Event()
        self._last_reap_epoch = 0.0

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()

    def notify_new_job(self) -> None:
        """Wake the idle worker loop immediately when a new email job is enqueued."""
        self._wake_event.set()

    async def _run_job(self, job: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        job_id = job["id"]
        user = await self.store.get_user_by_id(job["user_id"])
        if user is None:
            await self.store.mark_job_dlq(
                job_id=job_id,
                attempts=job["attempts"] + 1,
                error=f"User not found: {job['user_id']}",
            )
            return None

        gmail_client: Optional[GmailClient] = None
        try:
            if job.get("payload_json"):
                email_payload = EmailPayload.model_validate(job["payload_json"])
            elif self.message_fetcher is not None:
                email_payload = await self.message_fetcher(job, user)
            elif user.get("oauth_token_enc"):
                access_token = await get_valid_access_token(
                    user=user,
                    store=self.store,
                    settings=self.settings,
                    http_client=self._http_client,
                )
                gmail_client = self.gmail_client_factory(access_token)
                try:
                    email_payload = await gmail_client.get_message(job["gmail_message_id"])
                except GmailAPIError as api_exc:
                    if api_exc.status_code != 401:
                        raise
                    await gmail_client.aclose()
                    access_token = await get_valid_access_token(
                        user=user,
                        store=self.store,
                        settings=self.settings,
                        force_refresh=True,
                        http_client=self._http_client,
                    )
                    gmail_client = self.gmail_client_factory(access_token)
                    email_payload = await gmail_client.get_message(job["gmail_message_id"])
            else:
                raise RuntimeError(
                    f"Job {job_id} has no payload_json and user has no encrypted OAuth token"
                )

            result = await process_email_pipeline(
                email=email_payload,
                user=user,
                job_id=job_id,
                store=self.store,
                llm_router=self.llm_router,
                settings=self.settings,
                gmail_client=gmail_client,
                telegram_notifier=self.telegram_notifier,
            )
            await self.store.mark_job_done(job_id)
            return result

        except GmailInvalidGrantError as exc:
            # Mark user as needing reconnect so Settings surfaces a calm prompt
            mark_fn = getattr(self.store, "set_user_gmail_needs_reconnect", None)
            if mark_fn is not None:
                await mark_fn(user["id"], True)
            await self.store.mark_job_dlq(
                job_id=job_id,
                attempts=job["attempts"] + 1,
                error=f"invalid_grant: {exc}",
            )
            logger.warning("Job %s moved to DLQ (invalid_grant)", job_id, extra={"job_id": job_id})
            return None

        except GmailRateLimitError as exc:
            next_attempt = job["attempts"] + 1
            max_attempts = job.get("max_attempts", self.settings.worker_max_attempts)
            if next_attempt >= max_attempts:
                await self.store.mark_job_dlq(
                    job_id=job_id, attempts=next_attempt, error=str(exc)
                )
            else:
                delay = max(exc.retry_after_seconds, compute_backoff_seconds(next_attempt))
                await self.store.reschedule_job(
                    job_id=job_id,
                    attempts=next_attempt,
                    delay_seconds=delay,
                    error=str(exc),
                )
            logger.warning("Gmail rate limit on job %s (attempt %d)", job_id, next_attempt, extra={"job_id": job_id})
            return None

        except AllProvidersUnavailableError as exc:
            next_attempt = job["attempts"] + 1
            max_attempts = job.get("max_attempts", self.settings.worker_max_attempts)
            if next_attempt >= max_attempts:
                await self.store.mark_job_dlq(
                    job_id=job_id, attempts=next_attempt, error=str(exc)
                )
                logger.error("Job %s moved to DLQ after %d attempts", job_id, next_attempt, extra={"job_id": job_id})
            else:
                delay = compute_backoff_seconds(next_attempt)
                await self.store.reschedule_job(
                    job_id=job_id,
                    attempts=next_attempt,
                    delay_seconds=delay,
                    error=str(exc),
                )
                logger.warning(
                    "Job %s rescheduled (attempt %d/%d, delay=%.1fs)",
                    job_id,
                    next_attempt,
                    max_attempts,
                    delay,
                    extra={"job_id": job_id},
                )
            return None

        except Exception as exc:
            next_attempt = job["attempts"] + 1
            max_attempts = job.get("max_attempts", self.settings.worker_max_attempts)
            if next_attempt >= max_attempts:
                await self.store.mark_job_dlq(
                    job_id=job_id, attempts=next_attempt, error=str(exc)
                )
            else:
                delay = compute_backoff_seconds(next_attempt)
                await self.store.reschedule_job(
                    job_id=job_id,
                    attempts=next_attempt,
                    delay_seconds=delay,
                    error=str(exc),
                )
            logger.exception("Worker error processing job %s", job_id, extra={"job_id": job_id})
            return None

        finally:
            if gmail_client is not None:
                await gmail_client.aclose()

    async def process_one(self) -> Optional[Dict[str, Any]]:
        """Claim and process a single pending job. Returns the processed row or None."""
        claimed = await self.store.claim_jobs(limit=1)
        if not claimed:
            return None
        return await self._run_job(claimed[0])

    async def process_job_by_id(
        self, job_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        """Claim and process ONE specific pending job strictly scoped to ``user_id``."""
        job = await self.store.claim_job_by_id(job_id, user_id)
        if job is None:
            return None
        return await self._run_job(job)

    async def _maybe_reap_stale(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_reap_epoch) < 60.0:
            return
        self._last_reap_epoch = now
        reap_fn = getattr(self.store, "reclaim_stale_jobs", None)
        if reap_fn is None:
            return
        try:
            reclaimed = await reap_fn(self.settings.worker_stale_job_seconds)
            if reclaimed > 0:
                logger.warning("Reclaimed %d stale processing job(s)", reclaimed)
        except Exception as exc:
            logger.warning("Stale-job reaper error: %s", exc)

    async def run_forever(self) -> None:
        """Event-driven loop: drains immediately when woken, sleeps calmly when idle."""
        await self._maybe_reap_stale(force=True)
        idle_timeout = max(0.05, float(self.settings.worker_idle_poll_seconds))

        while not self._stop_event.is_set():
            await self._maybe_reap_stale()
            self._wake_event.clear()
            processed = await self.process_one()
            if processed is not None:
                # Tight loop while work exists
                continue
            # Queue is empty: wait quietly for notify_new_job() or idle timeout
            try:
                await asyncio.wait_for(self._wake_event.wait(), timeout=idle_timeout)
            except asyncio.TimeoutError:
                pass


async def run_standalone_worker() -> None:
    """Entry point for running the MailSquish worker as a dedicated process/container."""
    from app.config import get_settings
    from app.db import create_store
    from app.logging_utils import configure_structured_logging

    settings = get_settings()
    configure_structured_logging(settings.log_level)
    settings.validate_production_secrets()

    limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
    async with httpx.AsyncClient(limits=limits, timeout=15.0) as http_client:
        store_or_coro = create_store(settings)
        store = await store_or_coro if asyncio.iscoroutine(store_or_coro) else store_or_coro
        router = LLMRouter(settings=settings, store=store, http_client=http_client)
        notifier = TelegramNotifier(settings=settings, http_client=http_client)
        worker = TriageWorker(
            store=store,
            llm_router=router,
            settings=settings,
            telegram_notifier=notifier,
            http_client=http_client,
        )
        try:
            tasks = [
                asyncio.create_task(worker.run_forever())
                for _ in range(max(1, settings.worker_concurrency))
            ]
            logger.info("MailSquish worker pool started (concurrency=%d)", len(tasks))
            await asyncio.gather(*tasks)
        finally:
            worker.stop()
            await store.close()


if __name__ == "__main__":
    asyncio.run(run_standalone_worker())
