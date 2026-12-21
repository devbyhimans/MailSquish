"""Async durable queue worker using FOR UPDATE SKIP LOCKED, exponential backoff + jitter, and DLQ."""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Callable, Dict, Optional

from app.config import Settings
from app.gmail_client import (
    GmailAPIError,
    GmailClient,
    GmailInvalidGrantError,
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
    """Single async worker loop claiming jobs atomically from email_jobs."""

    def __init__(
        self,
        store: Any,
        llm_router: LLMRouter,
        settings: Settings,
        telegram_notifier: Optional[TelegramNotifier] = None,
        gmail_client_factory: Optional[Callable[[str], GmailClient]] = None,
        message_fetcher: Optional[Callable[[Dict[str, Any], Dict[str, Any]], Any]] = None,
    ) -> None:
        self.store = store
        self.llm_router = llm_router
        self.settings = settings
        self.telegram_notifier = telegram_notifier
        self.gmail_client_factory = gmail_client_factory or (lambda token: GmailClient(token))
        self.message_fetcher = message_fetcher
        self._stop_event = asyncio.Event()

    def stop(self) -> None:
        self._stop_event.set()

    async def process_one(self) -> Optional[Dict[str, Any]]:
        """Claim and process a single pending job. Returns the processed row or None."""
        claimed = await self.store.claim_jobs(limit=1)
        if not claimed:
            return None

        job = claimed[0]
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
            # Resolve email payload (embedded sandbox payload, custom fetcher, or Gmail API)
            if job.get("payload_json"):
                email_payload = EmailPayload.model_validate(job["payload_json"])
            elif self.message_fetcher is not None:
                email_payload = await self.message_fetcher(job, user)
            elif user.get("oauth_token_enc"):
                access_token = await get_valid_access_token(
                    user=user, store=self.store, settings=self.settings
                )
                gmail_client = self.gmail_client_factory(access_token)
                try:
                    email_payload = await gmail_client.get_message(job["gmail_message_id"])
                except GmailAPIError as api_exc:
                    if api_exc.status_code != 401:
                        raise
                    # Token may have expired early — refresh once and retry
                    await gmail_client.aclose()
                    access_token = await get_valid_access_token(
                        user=user,
                        store=self.store,
                        settings=self.settings,
                        force_refresh=True,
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
            # Permanent OAuth revocation — route straight to DLQ
            await self.store.mark_job_dlq(
                job_id=job_id,
                attempts=job["attempts"] + 1,
                error=f"invalid_grant: {exc}",
            )
            logger.warning("Job %s moved to DLQ (invalid_grant)", job_id)
            return None

        except AllProvidersUnavailableError as exc:
            next_attempt = job["attempts"] + 1
            max_attempts = job.get("max_attempts", self.settings.worker_max_attempts)
            if next_attempt >= max_attempts:
                await self.store.mark_job_dlq(
                    job_id=job_id, attempts=next_attempt, error=str(exc)
                )
                logger.error("Job %s moved to DLQ after %d attempts", job_id, next_attempt)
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
            logger.exception("Worker error processing job %s", job_id)
            return None

        finally:
            if gmail_client is not None:
                await gmail_client.aclose()

    async def run_forever(self) -> None:
        """Continuously poll for pending jobs until stopped."""
        while not self._stop_event.is_set():
            processed = await self.process_one()
            if processed is None:
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.settings.worker_poll_interval_seconds,
                    )
                except asyncio.TimeoutError:
                    pass


async def run_standalone_worker() -> None:
    """Entry point for running the MailSquish worker as a dedicated process/container."""
    from app.config import get_settings
    from app.db import create_store

    settings = get_settings()
    store_or_coro = create_store(settings)
    store = await store_or_coro if asyncio.iscoroutine(store_or_coro) else store_or_coro
    router = LLMRouter(settings=settings, store=store)
    notifier = TelegramNotifier(settings=settings)
    worker = TriageWorker(store=store, llm_router=router, settings=settings, telegram_notifier=notifier)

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
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_standalone_worker())
