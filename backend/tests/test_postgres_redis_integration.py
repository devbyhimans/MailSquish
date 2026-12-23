"""Real PostgreSQL 16 + Redis 7 integration tests.

Automatically runs in CI when ``TEST_DATABASE_URL`` and ``TEST_REDIS_URL`` are set.
Skips cleanly on developer machines without local Postgres/Redis containers.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.db import PostgresRedisStore

TEST_DB = os.environ.get("TEST_DATABASE_URL", "").strip()
TEST_REDIS = os.environ.get("TEST_REDIS_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not (TEST_DB and TEST_REDIS),
    reason="Set TEST_DATABASE_URL and TEST_REDIS_URL to run live Postgres/Redis integration tests.",
)


@pytest.mark.asyncio
async def test_pg_redis_migrations_queue_locks_and_tokens():
    settings = Settings(
        app_env="ci",
        demo_mode=True,
        use_in_memory_demo_store=False,
        database_url=TEST_DB,
        database_url_unpooled=TEST_DB,
        redis_url=TEST_REDIS,
    )
    store = await PostgresRedisStore.create(settings)
    try:
        # 1. Verify schema_migrations recorded all SQL files idempotently
        async with store.pool.acquire() as conn:
            applied = await conn.fetch("SELECT filename FROM schema_migrations ORDER BY filename")
            names = [r["filename"] for r in applied]
        assert "001_init.sql" in names
        assert "002_product_v2.sql" in names
        assert "003_hardening.sql" in names

        # 2. Verify idempotent job enqueue + atomic SKIP LOCKED claims
        uniq_email = f"ci-{uuid.uuid4().hex[:8]}@example.com"
        user = await store.create_user(email=uniq_email)
        assert await store.enqueue_email_job(user["id"], "ci-msg-1") is True
        assert await store.enqueue_email_job(user["id"], "ci-msg-1") is False

        claimed_results = await asyncio.gather(
            store.claim_jobs(limit=1),
            store.claim_jobs(limit=1),
        )
        total_claimed = sum(len(c) for c in claimed_results)
        assert total_claimed == 1

        # 3. Verify stuck-job reaper reclaims expired processing row
        claimed_job = [c for c in claimed_results if c][0][0]
        async with store.pool.acquire() as conn:
            await conn.execute(
                "UPDATE email_jobs SET locked_at = $2 WHERE id = $1::uuid",
                claimed_job["id"],
                datetime.now(timezone.utc) - timedelta(seconds=600),
            )
        reclaimed = await store.reclaim_stale_jobs(stale_after_seconds=300)
        assert reclaimed >= 1

        # 4. Verify Lua sync lock ownership + dirty flag
        tok1 = await store.acquire_sync_lock(user["id"], ttl_seconds=20)
        assert tok1 is not None
        assert await store.acquire_sync_lock(user["id"], ttl_seconds=20) is None
        assert await store.release_sync_lock(user["id"], "wrong-token") is False
        assert await store.release_sync_lock(user["id"], tok1) is True

        await store.mark_sync_dirty(user["id"], ttl_seconds=30)
        assert await store.consume_sync_dirty(user["id"]) is True
        assert await store.consume_sync_dirty(user["id"]) is False

        # 5. Verify atomic GETDEL Telegram link token redemption
        tg_tok = f"tok-{uuid.uuid4().hex}"
        await store.save_telegram_link_token(tg_tok, user["id"], ttl_seconds=60)
        redeems = await asyncio.gather(
            store.consume_telegram_link_token(tg_tok),
            store.consume_telegram_link_token(tg_tok),
        )
        assert sorted(r for r in redeems if r) == [user["id"]]

        # 6. Verify SQL overview aggregation
        counts = await store.get_overview_counts(user["id"])
        assert counts["pending_jobs"] >= 1
    finally:
        await store.close()
