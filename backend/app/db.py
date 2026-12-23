"""Data store layer: PostgreSQL (asyncpg) + Redis (redis.asyncio) and InMemoryDemoStore.

PostgresRedisStore uses exact SQL semantics:
- ``INSERT ... ON CONFLICT (user_id, gmail_message_id) DO NOTHING``
- ``SELECT ... FROM email_jobs WHERE status = 'pending' AND next_run_at <= NOW()
   ORDER BY next_run_at ASC, created_at ASC FOR UPDATE SKIP LOCKED LIMIT $1``
- Redis SET NX EX sync locks, sender rule cache, and circuit-breaker state machine.

InMemoryDemoStore mirrors those exact semantics with asyncio.Lock for deterministic
offline pytest execution and zero-infra DEMO_MODE local runs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import ssl
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import asyncpg
import redis.asyncio as aioredis

from app.config import Settings
from app.schemas import CircuitState

logger = logging.getLogger("mailsquish.db")


def prepare_asyncpg_dsn(dsn: str) -> Tuple[str, Optional[ssl.SSLContext], bool]:
    """Normalize a Postgres DSN for asyncpg, especially Neon pooled/unpooled URLs.

    Returns ``(clean_dsn, ssl_context, is_pooler)``:
    - Strips libpq-only ``channel_binding`` parameter that asyncpg rejects.
    - Converts ``sslmode=require`` (or higher) into an SSL context argument.
    - Detects Neon PgBouncer pooler hosts (``-pooler``) so callers disable
      prepared statement caching (``statement_cache_size=0``).
    """
    parsed = urlparse(dsn)
    is_pooler = "-pooler" in (parsed.hostname or "")
    params = parse_qsl(parsed.query, keep_blank_values=True)
    use_ssl = False
    filtered: List[Tuple[str, str]] = []
    for k, v in params:
        kl = k.lower()
        if kl == "channel_binding":
            continue
        if kl == "sslmode":
            if v.lower() in ("require", "verify-ca", "verify-full", "prefer"):
                use_ssl = True
            continue
        filtered.append((k, v))
    clean_query = urlencode(filtered)
    clean_dsn = urlunparse(parsed._replace(query=clean_query))
    ssl_arg = ssl.create_default_context() if use_ssl else None
    return clean_dsn, ssl_arg, is_pooler


DEFAULT_CATEGORY_PREFS: Dict[str, str] = {
    "work": "instant",
    "jobs": "instant",
    "banks": "instant",
    "travel": "instant",
    "shopping": "daily_summary",
    "newsletters": "auto_skip",
}

LEGACY_ACTION_MAP: Dict[str, str] = {
    "vip": "super_important",
    "mute": "always_skip",
}

VALID_RULE_ACTIONS = ("super_important", "keep_inbox", "daily_summary", "always_skip")


def normalize_rule_action(action: str) -> str:
    """Normalize legacy ('vip'/'mute') or 4-tier actions to canonical Product V2 values."""
    cleaned = str(action or "").strip().lower()
    mapped = LEGACY_ACTION_MAP.get(cleaned, cleaned)
    if mapped not in VALID_RULE_ACTIONS:
        raise ValueError(f"Invalid rule action: {action}")
    return mapped


def normalize_rule_pattern(pattern: str, pattern_type: str = "email") -> str:
    """Lowercase and trim a sender rule pattern; strip leading '@' for domain rules."""
    norm = str(pattern or "").strip().lower()
    if pattern_type == "domain":
        norm = norm.lstrip("@")
        if "@" in norm:
            norm = norm.split("@", 1)[1]
    return norm


# Postgres advisory lock ID ensuring rolling deploys never race on DDL migrations
_MIGRATION_ADVISORY_LOCK_ID = 74839201

# Atomic Redis Lua scripts
_LUA_RELEASE_LOCK = (
    "if redis.call('GET', KEYS[1]) == ARGV[1] then "
    "return redis.call('DEL', KEYS[1]) else return 0 end"
)
_LUA_GETDEL = (
    "local v = redis.call('GET', KEYS[1]) "
    "if v then redis.call('DEL', KEYS[1]) end "
    "return v"
)


def _default_user_v2_fields() -> Dict[str, Any]:
    return {
        "safe_mode": True,
        "paused_until": None,
        "work_domain": None,
        "category_prefs": dict(DEFAULT_CATEGORY_PREFS),
        "keyword_boosters": [],
        "digest_enabled": True,
        "digest_hour": 19,
        "user_timezone": "Asia/Kolkata",
        "quiet_hours_enabled": False,
        "quiet_start_hour": 23,
        "quiet_end_hour": 8,
        "last_digest_sent_at": None,
        "gmail_needs_reconnect": False,
    }


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def extract_email_and_domain(sender: str) -> Tuple[str, str]:
    """Normalize 'Name <user@domain.com>' into ('user@domain.com', 'domain.com')."""
    s = sender.strip().lower()
    if "<" in s and ">" in s:
        s = s.split("<", 1)[1].split(">", 1)[0].strip()
    domain = s.split("@", 1)[1] if "@" in s else s
    return s, domain


# =============================================================================
# Redis-backed (or in-memory) state helpers
# =============================================================================

@dataclass
class CircuitRecord:
    state: CircuitState = "CLOSED"
    consecutive_failures: int = 0
    open_until: float = 0.0


class InMemoryDemoStore:
    """In-memory async replica of Postgres + Redis preserving queue, lock, and circuit semantics."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.users: Dict[str, Dict[str, Any]] = {}
        self.users_by_email: Dict[str, str] = {}
        self.sender_rules: Dict[str, Dict[str, Any]] = {}  # key: f"{user_id}:{pattern}"
        self.email_jobs: Dict[str, Dict[str, Any]] = {}  # key: job id
        self.email_jobs_unique: Dict[Tuple[str, str], str] = {}  # (user_id, gmail_message_id) -> job_id
        self.processed_emails: Dict[str, Dict[str, Any]] = {}  # key: id
        self.processed_unique: Dict[Tuple[str, str], str] = {}  # (user_id, gmail_message_id) -> id

        # Redis replicas
        self._redis_locks: Dict[str, Tuple[str, float]] = {}  # key -> (token, expire_epoch)
        self._sync_dirty: Dict[str, float] = {}  # user_id -> expire_epoch
        self._rules_cache: Dict[str, Tuple[List[Dict[str, Any]], float]] = {}
        self._circuits: Dict[str, CircuitRecord] = {}
        self._probe_locks: Dict[str, Tuple[str, float]] = {}  # provider -> (token, expire_epoch)
        self._tg_link_tokens: Dict[str, Tuple[str, float]] = {}
        self._rate_limits: Dict[str, List[float]] = {}
        self.closed: bool = False

    async def close(self) -> None:
        self.closed = True

    async def ensure_demo_user(self, email: str = "demo@mailsquish.local") -> Dict[str, Any]:
        async with self._lock:
            if email in self.users_by_email:
                return dict(self.users[self.users_by_email[email]])
            uid = str(uuid.uuid4())
            now = utcnow()
            user = {
                "id": uid,
                "email": email,
                "display_name": "Demo Inbox",
                "oauth_token_enc": None,
                "last_history_id": "1000",
                "watch_expires_at": now + timedelta(days=5),
                "interests_prompt": (
                    "Job interviews, engineering opportunities, bank alerts, OTPs, "
                    "flight tickets, and urgent personal messages."
                ),
                "telegram_chat_id": "demo-chat",
                "is_active": True,
                **_default_user_v2_fields(),
                "created_at": now,
                "updated_at": now,
            }
            self.users[uid] = user
            self.users_by_email[email] = uid
            # Seed starter rules so priority matching is immediately visible
            for pattern, ptype, action, label in [
                ("alerts@yourbank.example", "email", "super_important", "My Bank"),
                ("deals-noreply@shopspam.example", "domain", "always_skip", "Promo Noise"),
            ]:
                key = f"{uid}:{pattern}"
                self.sender_rules[key] = {
                    "id": str(uuid.uuid4()),
                    "user_id": uid,
                    "pattern": pattern,
                    "pattern_type": ptype,
                    "action": action,
                    "label": label,
                    "created_at": now,
                }
            return dict(user)

    async def create_user(
        self,
        email: str,
        display_name: str = "",
        oauth_token_enc: Optional[bytes] = None,
        last_history_id: Optional[str] = None,
        watch_expires_at: Optional[datetime] = None,
        telegram_chat_id: Optional[str] = None,
        interests_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self._lock:
            if email in self.users_by_email:
                uid = self.users_by_email[email]
                user = self.users[uid]
                if oauth_token_enc is not None:
                    user["oauth_token_enc"] = oauth_token_enc
                if last_history_id is not None:
                    user["last_history_id"] = last_history_id
                if watch_expires_at is not None:
                    user["watch_expires_at"] = watch_expires_at
                if telegram_chat_id is not None:
                    user["telegram_chat_id"] = telegram_chat_id
                if interests_prompt is not None:
                    user["interests_prompt"] = interests_prompt
                user["updated_at"] = utcnow()
                return dict(user)
            uid = str(uuid.uuid4())
            now = utcnow()
            user = {
                "id": uid,
                "email": email,
                "display_name": display_name,
                "oauth_token_enc": oauth_token_enc,
                "last_history_id": last_history_id,
                "watch_expires_at": watch_expires_at,
                "interests_prompt": interests_prompt
                or "Job interviews, bank alerts, OTPs, flight tickets, and urgent personal messages.",
                "telegram_chat_id": telegram_chat_id,
                "is_active": True,
                **_default_user_v2_fields(),
                "created_at": now,
                "updated_at": now,
            }
            self.users[uid] = user
            self.users_by_email[email] = uid
            return dict(user)

    async def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            u = self.users.get(user_id)
            return dict(u) if u else None

    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            uid = self.users_by_email.get(email.lower()) or self.users_by_email.get(email)
            return dict(self.users[uid]) if uid else None

    async def get_user_by_telegram_chat_id(self, chat_id: str) -> Optional[Dict[str, Any]]:
        target = str(chat_id)
        async with self._lock:
            for u in self.users.values():
                if u.get("telegram_chat_id") is not None and str(u.get("telegram_chat_id")) == target:
                    return dict(u)
        return None

    async def set_user_gmail_needs_reconnect(self, user_id: str, value: bool) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["gmail_needs_reconnect"] = bool(value)
                self.users[user_id]["updated_at"] = utcnow()

    async def update_user_history_id(self, user_id: str, history_id: str) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["last_history_id"] = str(history_id)
                self.users[user_id]["updated_at"] = utcnow()

    async def update_user_oauth_token(self, user_id: str, oauth_token_enc: bytes) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["oauth_token_enc"] = oauth_token_enc
                self.users[user_id]["updated_at"] = utcnow()

    async def update_user_telegram_chat_id(self, user_id: str, chat_id: str) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["telegram_chat_id"] = str(chat_id)
                self.users[user_id]["updated_at"] = utcnow()

    async def update_user_interests(self, user_id: str, interests_prompt: str) -> Dict[str, Any]:
        async with self._lock:
            u = self.users[user_id]
            u["interests_prompt"] = interests_prompt
            u["updated_at"] = utcnow()
            return dict(u)

    async def update_user_settings(
        self, user_id: str, fields: Dict[str, Any]
    ) -> Dict[str, Any]:
        allowed = {
            "safe_mode",
            "work_domain",
            "category_prefs",
            "keyword_boosters",
            "interests_prompt",
            "digest_enabled",
            "digest_hour",
            "user_timezone",
            "quiet_hours_enabled",
            "quiet_start_hour",
            "quiet_end_hour",
        }
        async with self._lock:
            u = self.users[user_id]
            for k, v in fields.items():
                if k in allowed:
                    u[k] = dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v
            u["updated_at"] = utcnow()
            return dict(u)

    async def set_user_pause(
        self, user_id: str, is_active: bool, paused_until: Optional[datetime]
    ) -> Dict[str, Any]:
        async with self._lock:
            u = self.users[user_id]
            u["is_active"] = bool(is_active)
            u["paused_until"] = paused_until
            u["updated_at"] = utcnow()
            return dict(u)

    async def get_digest_eligible_users(self) -> List[Dict[str, Any]]:
        now = utcnow()
        async with self._lock:
            return [
                dict(u)
                for u in self.users.values()
                if u.get("is_active")
                and (u.get("paused_until") is None or u["paused_until"] <= now)
                and u.get("digest_enabled", True)
                and bool(u.get("telegram_chat_id"))
            ]

    async def update_last_digest_sent_at(
        self, user_id: str, sent_at: Optional[datetime] = None
    ) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["last_digest_sent_at"] = sent_at or utcnow()
                self.users[user_id]["updated_at"] = utcnow()

    async def get_expiring_watches(self, hours: int = 48) -> List[Dict[str, Any]]:
        cutoff = utcnow() + timedelta(hours=hours)
        async with self._lock:
            return [
                dict(u)
                for u in self.users.values()
                if u.get("is_active")
                and u.get("oauth_token_enc") is not None
                and (
                    u.get("watch_expires_at") is None
                    or u["watch_expires_at"] <= cutoff
                )
            ]

    async def update_user_watch_expiry(
        self, user_id: str, expires_at: datetime, history_id: Optional[str] = None
    ) -> None:
        async with self._lock:
            if user_id in self.users:
                self.users[user_id]["watch_expires_at"] = expires_at
                if history_id is not None:
                    self.users[user_id]["last_history_id"] = str(history_id)
                self.users[user_id]["updated_at"] = utcnow()

    # -- Redis Sync Lock (token-owned + burst dirty flag) --
    async def acquire_sync_lock(self, user_id: str, ttl_seconds: int = 20) -> Optional[str]:
        key = f"lock:sync:{user_id}"
        now = time.monotonic()
        token = secrets.token_urlsafe(16)
        async with self._lock:
            existing = self._redis_locks.get(key)
            if existing and existing[1] > now:
                return None
            self._redis_locks[key] = (token, now + ttl_seconds)
            return token

    async def release_sync_lock(self, user_id: str, lock_token: Optional[str]) -> bool:
        if not lock_token:
            return False
        key = f"lock:sync:{user_id}"
        async with self._lock:
            existing = self._redis_locks.get(key)
            if existing and existing[0] == lock_token:
                self._redis_locks.pop(key, None)
                return True
            return False

    async def mark_sync_dirty(self, user_id: str, ttl_seconds: int = 60) -> None:
        async with self._lock:
            self._sync_dirty[user_id] = time.monotonic() + ttl_seconds

    async def consume_sync_dirty(self, user_id: str) -> bool:
        now = time.monotonic()
        async with self._lock:
            exp = self._sync_dirty.pop(user_id, 0.0)
            return exp > now

    async def check_rate_limit(
        self, key: str, limit: int, window_seconds: int = 60
    ) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            hits = [t for t in self._rate_limits.get(key, []) if t > cutoff]
            if len(hits) >= limit:
                retry_after = max(1, int(window_seconds - (now - hits[0])))
                self._rate_limits[key] = hits
                return False, retry_after
            hits.append(now)
            self._rate_limits[key] = hits
            return True, 0

    async def save_telegram_link_token(
        self, token: str, user_id: str, ttl_seconds: int = 900
    ) -> None:
        async with self._lock:
            self._tg_link_tokens[token] = (user_id, time.monotonic() + ttl_seconds)

    async def consume_telegram_link_token(self, token: str) -> Optional[str]:
        now = time.monotonic()
        async with self._lock:
            entry = self._tg_link_tokens.pop(token, None)
            if not entry or entry[1] <= now:
                return None
            return entry[0]

    # -- Sender Rules + Redis Cache --
    async def list_sender_rules(self, user_id: str) -> List[Dict[str, Any]]:
        async with self._lock:
            rules = [dict(r) for r in self.sender_rules.values() if r["user_id"] == user_id]
        rules.sort(key=lambda r: r["created_at"], reverse=True)
        return rules

    async def get_cached_sender_rules(self, user_id: str) -> List[Dict[str, Any]]:
        now = time.monotonic()
        async with self._lock:
            cached = self._rules_cache.get(user_id)
            if cached and cached[1] > now:
                return [dict(r) for r in cached[0]]
            rules = [dict(r) for r in self.sender_rules.values() if r["user_id"] == user_id]
            self._rules_cache[user_id] = (rules, now + 300.0)
            return [dict(r) for r in rules]

    async def invalidate_rules_cache(self, user_id: str) -> None:
        async with self._lock:
            self._rules_cache.pop(user_id, None)

    async def is_rules_cache_populated(self, user_id: str) -> bool:
        now = time.monotonic()
        async with self._lock:
            cached = self._rules_cache.get(user_id)
            return bool(cached and cached[1] > now)

    async def upsert_sender_rule(
        self,
        user_id: str,
        pattern: str,
        pattern_type: str,
        action: str,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm_action = normalize_rule_action(action)
        norm = normalize_rule_pattern(pattern, pattern_type)
        key = f"{user_id}:{norm}"
        async with self._lock:
            existing = self.sender_rules.get(key)
            if existing:
                existing["pattern_type"] = pattern_type
                existing["action"] = norm_action
                if label is not None:
                    existing["label"] = label.strip() or None
                rule = dict(existing)
            else:
                rule = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "pattern": norm,
                    "pattern_type": pattern_type,
                    "action": norm_action,
                    "label": (label.strip() or None) if label is not None else None,
                    "created_at": utcnow(),
                }
                self.sender_rules[key] = rule
            self._rules_cache.pop(user_id, None)
            return dict(rule)

    async def delete_sender_rule(self, user_id: str, rule_id: str) -> bool:
        async with self._lock:
            target_key = None
            for k, r in self.sender_rules.items():
                if r["user_id"] == user_id and r["id"] == rule_id:
                    target_key = k
                    break
            if target_key is None:
                return False
            del self.sender_rules[target_key]
            self._rules_cache.pop(user_id, None)
            return True

    # -- Email Jobs Durable Queue --
    async def enqueue_email_job(
        self,
        user_id: str,
        gmail_message_id: str,
        history_id: Optional[str] = None,
        payload_json: Optional[Dict[str, Any]] = None,
        max_attempts: int = 5,
    ) -> bool:
        """Insert job idempotently (ON CONFLICT DO NOTHING). Returns True if newly inserted."""
        uniq = (user_id, gmail_message_id)
        async with self._lock:
            if uniq in self.email_jobs_unique:
                return False
            jid = str(uuid.uuid4())
            now = utcnow()
            job = {
                "id": jid,
                "user_id": user_id,
                "gmail_message_id": gmail_message_id,
                "history_id": str(history_id) if history_id is not None else None,
                "payload_json": payload_json,
                "status": "pending",
                "attempts": 0,
                "max_attempts": max_attempts,
                "next_run_at": now,
                "locked_at": None,
                "last_error": None,
                "created_at": now,
                "updated_at": now,
            }
            self.email_jobs[jid] = job
            self.email_jobs_unique[uniq] = jid
            return True

    async def enqueue_batch_and_update_cursor(
        self,
        user_id: str,
        message_ids: List[str],
        new_history_id: Optional[str] = None,
        max_attempts: int = 5,
    ) -> int:
        inserted = 0
        for mid in message_ids:
            created = await self.enqueue_email_job(
                user_id=user_id,
                gmail_message_id=mid,
                history_id=new_history_id,
                max_attempts=max_attempts,
            )
            if created:
                inserted += 1
        if new_history_id is not None:
            await self.update_user_history_id(user_id, new_history_id)
        return inserted

    async def claim_jobs(self, limit: int = 1) -> List[Dict[str, Any]]:
        """Atomically claim pending jobs (mirrors FOR UPDATE SKIP LOCKED)."""
        now = utcnow()
        async with self._lock:
            candidates = [
                j
                for j in self.email_jobs.values()
                if j["status"] == "pending" and j["next_run_at"] <= now
            ]
            candidates.sort(key=lambda j: (j["next_run_at"], j["created_at"]))
            claimed: List[Dict[str, Any]] = []
            for job in candidates[:limit]:
                job["status"] = "processing"
                job["locked_at"] = now
                job["updated_at"] = now
                claimed.append(dict(job))
            return claimed

    async def claim_job_by_id(
        self, job_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        """Atomically claim a specific pending job scoped strictly to ``user_id``."""
        now = utcnow()
        async with self._lock:
            job = self.email_jobs.get(job_id)
            if (
                not job
                or job["user_id"] != user_id
                or job["status"] != "pending"
            ):
                return None
            job["status"] = "processing"
            job["locked_at"] = now
            job["updated_at"] = now
            return dict(job)

    async def reclaim_stale_jobs(self, stale_after_seconds: int = 300) -> int:
        """Visibility-timeout reaper: reclaim stuck 'processing' jobs to pending or dlq."""
        now = utcnow()
        cutoff = now - timedelta(seconds=stale_after_seconds)
        reclaimed = 0
        async with self._lock:
            for job in self.email_jobs.values():
                if (
                    job["status"] == "processing"
                    and job.get("locked_at") is not None
                    and job["locked_at"] < cutoff
                ):
                    next_attempt = int(job.get("attempts", 0)) + 1
                    max_attempts = int(job.get("max_attempts", 5))
                    job["attempts"] = next_attempt
                    job["locked_at"] = None
                    job["updated_at"] = now
                    if next_attempt >= max_attempts:
                        job["status"] = "dlq"
                        job["last_error"] = "Visibility timeout exceeded (worker crash/restart)"
                    else:
                        job["status"] = "pending"
                        job["next_run_at"] = now + timedelta(seconds=30)
                        job["last_error"] = "Reclaimed after visibility timeout"
                    reclaimed += 1
        return reclaimed

    async def mark_job_done(self, job_id: str) -> None:
        async with self._lock:
            job = self.email_jobs.get(job_id)
            if job:
                job["status"] = "done"
                job["locked_at"] = None
                job["updated_at"] = utcnow()

    async def reschedule_job(
        self, job_id: str, attempts: int, delay_seconds: float, error: str
    ) -> None:
        async with self._lock:
            job = self.email_jobs.get(job_id)
            if job:
                job["status"] = "pending"
                job["attempts"] = attempts
                job["next_run_at"] = utcnow() + timedelta(seconds=delay_seconds)
                job["locked_at"] = None
                job["last_error"] = error
                job["updated_at"] = utcnow()

    async def mark_job_dlq(self, job_id: str, attempts: int, error: str) -> None:
        async with self._lock:
            job = self.email_jobs.get(job_id)
            if job:
                job["status"] = "dlq"
                job["attempts"] = attempts
                job["locked_at"] = None
                job["last_error"] = error
                job["updated_at"] = utcnow()

    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            j = self.email_jobs.get(job_id)
            return dict(j) if j else None

    async def list_jobs(
        self, status: Optional[str] = None, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        async with self._lock:
            jobs = [
                dict(j)
                for j in self.email_jobs.values()
                if (status is None or j["status"] == status)
                and (user_id is None or j["user_id"] == user_id)
            ]
        return jobs

    # -- Processed Emails --
    async def save_processed_email(self, record: Dict[str, Any]) -> Dict[str, Any]:
        uniq = (record["user_id"], record["gmail_message_id"])
        async with self._lock:
            if uniq in self.processed_unique:
                return dict(self.processed_emails[self.processed_unique[uniq]])
            pid = str(uuid.uuid4())
            row = {
                "id": pid,
                "user_id": record["user_id"],
                "job_id": record.get("job_id"),
                "gmail_message_id": record["gmail_message_id"],
                "sender": record["sender"],
                "subject": record["subject"],
                "snippet": record.get("snippet", ""),
                "stage_resolved": record["stage_resolved"],
                "bucket": record["bucket"],
                "confidence": float(record["confidence"]),
                "summary": record["summary"],
                "summary_bullets": list(record.get("summary_bullets") or []),
                "action_needed": record.get("action_needed"),
                "reason": record.get("reason", ""),
                "llm_provider": record.get("llm_provider"),
                "latency_ms": int(record.get("latency_ms", 0)),
                "gmail_action": record.get("gmail_action", "left_in_inbox"),
                "user_override": record.get("user_override"),
                "included_in_digest": bool(record.get("included_in_digest", False)),
                "deferred_alert": bool(record.get("deferred_alert", False)),
                "created_at": utcnow(),
            }
            self.processed_emails[pid] = row
            self.processed_unique[uniq] = pid
            return dict(row)

    async def get_processed_by_message_id(
        self, gmail_message_id: str, user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        async with self._lock:
            for r in self.processed_emails.values():
                if r["gmail_message_id"] == gmail_message_id and (
                    user_id is None or r["user_id"] == user_id
                ):
                    return dict(r)
        return None

    async def get_processed_by_id(
        self, processed_id: str, user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        async with self._lock:
            r = self.processed_emails.get(processed_id)
            if not r:
                return None
            if user_id is not None and r["user_id"] != user_id:
                return None
            return dict(r)

    async def list_processed_emails(
        self, user_id: str, bucket: Optional[str] = None, limit: int = 100
    ) -> List[Dict[str, Any]]:
        async with self._lock:
            rows = [
                dict(r)
                for r in self.processed_emails.values()
                if r["user_id"] == user_id and (bucket is None or r["bucket"] == bucket)
            ]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows[:limit]

    async def set_user_override(
        self, user_id: str, gmail_message_id: str, override: str
    ) -> Optional[Dict[str, Any]]:
        async with self._lock:
            pid = self.processed_unique.get((user_id, gmail_message_id))
            if not pid:
                return None
            row = self.processed_emails[pid]
            row["user_override"] = override
            if override in ("vip", "super_important"):
                row["bucket"] = "urgent"
                row["gmail_action"] = "rescued_to_vip"
            elif override in ("mute", "always_skip", "skip"):
                row["bucket"] = "useless"
                row["gmail_action"] = "archived_ai_filtered"
            elif override in ("not_important", "not_imp", "keep_inbox", "daily_summary", "wrong"):
                row["bucket"] = "interesting"
                if override == "keep_inbox":
                    row["gmail_action"] = "moved_to_inbox"
            return dict(row)

    async def move_processed_email(
        self, user_id: str, processed_id: str, destination: str, gmail_action: str
    ) -> Optional[Dict[str, Any]]:
        async with self._lock:
            row = self.processed_emails.get(processed_id)
            if not row or row["user_id"] != user_id:
                return None
            row["gmail_action"] = gmail_action
            if destination == "inbox":
                row["user_override"] = "moved_to_inbox"
                if row["bucket"] == "useless":
                    row["bucket"] = "interesting"
            else:
                row["user_override"] = "moved_to_cleaned"
                row["bucket"] = "useless"
            return dict(row)

    async def get_pending_digest_emails(
        self, user_id: str, since_dt: datetime
    ) -> List[Dict[str, Any]]:
        async with self._lock:
            rows = [
                dict(r)
                for r in self.processed_emails.values()
                if r["user_id"] == user_id
                and not r.get("included_in_digest", False)
                and (
                    r["bucket"] in ("interesting", "useless")
                    or r.get("deferred_alert", False)
                )
                and r["created_at"] >= since_dt
            ]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows

    async def mark_emails_digested(
        self, user_id: str, email_ids: List[str]
    ) -> None:
        id_set = set(email_ids)
        async with self._lock:
            for r in self.processed_emails.values():
                if r["user_id"] == user_id and r["id"] in id_set:
                    r["included_in_digest"] = True

    async def mark_telegram_sent(
        self, user_id: str, gmail_message_id: str, sent_at: Optional[datetime] = None
    ) -> None:
        async with self._lock:
            pid = self.processed_unique.get((user_id, gmail_message_id))
            if pid and pid in self.processed_emails:
                self.processed_emails[pid]["telegram_sent_at"] = sent_at or utcnow()

    async def get_overview_counts(self, user_id: str) -> Dict[str, int]:
        async with self._lock:
            rows = [r for r in self.processed_emails.values() if r["user_id"] == user_id]
            pending = sum(1 for j in self.email_jobs.values() if j["user_id"] == user_id and j["status"] == "pending")
            dlq = sum(1 for j in self.email_jobs.values() if j["user_id"] == user_id and j["status"] == "dlq")
        return {
            "total": len(rows),
            "stage1": sum(1 for r in rows if r["stage_resolved"] == "stage1"),
            "stage2": sum(1 for r in rows if r["stage_resolved"] == "stage2"),
            "rescued": sum(1 for r in rows if r["bucket"] in ("urgent", "interesting")),
            "filtered": sum(1 for r in rows if r["bucket"] == "useless"),
            "uncertain": sum(1 for r in rows if r["bucket"] == "uncertain"),
            "pending_jobs": pending,
            "dlq_jobs": dlq,
        }

    # -- Circuit Breaker State (mirrors Redis + HALF_OPEN single-probe lock) --
    async def acquire_circuit_probe_lock(
        self, provider: str, ttl_seconds: int = 15
    ) -> Optional[str]:
        now = time.monotonic()
        token = secrets.token_urlsafe(12)
        async with self._lock:
            existing = self._probe_locks.get(provider)
            if existing and existing[1] > now:
                return None
            self._probe_locks[provider] = (token, now + ttl_seconds)
            return token

    async def release_circuit_probe_lock(
        self, provider: str, lock_token: Optional[str]
    ) -> None:
        if not lock_token:
            return
        async with self._lock:
            existing = self._probe_locks.get(provider)
            if existing and existing[0] == lock_token:
                self._probe_locks.pop(provider, None)
    async def get_circuit(self, provider: str) -> CircuitRecord:
        now = time.monotonic()
        async with self._lock:
            rec = self._circuits.get(provider)
            if rec is None:
                return CircuitRecord(state="CLOSED", consecutive_failures=0, open_until=0.0)
            if rec.state == "OPEN" and rec.open_until <= now:
                rec.state = "HALF_OPEN"
            return CircuitRecord(
                state=rec.state,
                consecutive_failures=rec.consecutive_failures,
                open_until=rec.open_until,
            )

    async def get_circuit_retry_after(self, provider: str) -> int:
        rec = await self.get_circuit(provider)
        if rec.state != "OPEN":
            return 0
        return max(0, int(rec.open_until - time.monotonic()))

    async def record_circuit_success(self, provider: str) -> None:
        async with self._lock:
            self._circuits[provider] = CircuitRecord(
                state="CLOSED", consecutive_failures=0, open_until=0.0
            )

    async def trip_circuit_open(self, provider: str, open_seconds: int) -> None:
        async with self._lock:
            existing = self._circuits.get(provider, CircuitRecord())
            existing.state = "OPEN"
            existing.consecutive_failures = max(existing.consecutive_failures + 1, 1)
            existing.open_until = time.monotonic() + open_seconds
            self._circuits[provider] = existing

    async def record_circuit_failure(
        self, provider: str, threshold: int, open_seconds: int
    ) -> CircuitState:
        async with self._lock:
            rec = self._circuits.get(provider, CircuitRecord())
            rec.consecutive_failures += 1
            if rec.state == "HALF_OPEN" or rec.consecutive_failures >= threshold:
                rec.state = "OPEN"
                rec.open_until = time.monotonic() + open_seconds
            self._circuits[provider] = rec
            return rec.state

    async def reset_all_circuits(self) -> None:
        async with self._lock:
            self._circuits.clear()


class PostgresRedisStore:
    """Production PostgreSQL (asyncpg / Neon) + Redis (redis.asyncio) data store."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        redis_client: Optional[aioredis.Redis],
        direct_dsn: Optional[str] = None,
        is_neon: bool = False,
    ) -> None:
        self.pool = pool
        self.redis = redis_client
        self.direct_dsn = direct_dsn
        self.is_neon = is_neon
        self.redis_connected = redis_client is not None
        # Used ONLY in DEMO_MODE when Redis is unavailable locally
        self._mem_lock = asyncio.Lock()
        self._mem_redis_locks: Dict[str, Any] = {}
        self._mem_rules_cache: Dict[str, Tuple[List[Dict[str, Any]], float]] = {}
        self._mem_circuits: Dict[str, CircuitRecord] = {}
        self._mem_tg_link_tokens: Dict[str, Tuple[str, float]] = {}

    @classmethod
    async def create(cls, settings: Settings) -> "PostgresRedisStore":
        clean_dsn, ssl_ctx, is_pooler = prepare_asyncpg_dsn(settings.database_url)
        is_neon = "neon.tech" in clean_dsn or bool(settings.neon_branch_id)
        pool_kwargs: Dict[str, Any] = {
            "dsn": clean_dsn,
            "min_size": 1,
            "max_size": 10,
        }
        if ssl_ctx is not None:
            pool_kwargs["ssl"] = ssl_ctx
        if is_pooler:
            # Neon PgBouncer transaction mode requires disabling prepared statement cache
            pool_kwargs["statement_cache_size"] = 0

        pool = await asyncpg.create_pool(**pool_kwargs)

        # Prefer direct (unpooled) connection for DDL migrations
        direct_dsn = settings.database_url_unpooled.strip() or settings.database_url

        redis_client: Optional[aioredis.Redis] = None
        try:
            candidate = aioredis.from_url(settings.redis_url, decode_responses=True)
            await candidate.ping()
            redis_client = candidate
        except Exception as exc:
            if settings.demo_mode:
                logger.warning(
                    "Redis unavailable (%s); using in-process lock/cache/circuit state for DEMO_MODE while Postgres stays live.",
                    exc,
                )
            else:
                await pool.close()
                raise

        store = cls(
            pool=pool,
            redis_client=redis_client,
            direct_dsn=direct_dsn,
            is_neon=is_neon,
        )
        await store.run_migrations()
        return store

    async def close(self) -> None:
        await self.pool.close()
        if self.redis is not None:
            await self.redis.aclose()

    async def run_migrations(self) -> None:
        """Apply pending SQL migrations once using a Postgres session advisory lock."""
        migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
        migration_files = sorted(migrations_dir.glob("*.sql"))

        async def _apply_on_conn(conn: asyncpg.Connection) -> None:
            await conn.execute("SELECT pg_advisory_lock($1)", _MIGRATION_ADVISORY_LOCK_ID)
            try:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        filename    TEXT PRIMARY KEY,
                        applied_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                applied_rows = await conn.fetch("SELECT filename FROM schema_migrations")
                applied = {r["filename"] for r in applied_rows}
                for path in migration_files:
                    if path.name in applied:
                        continue
                    sql = path.read_text(encoding="utf-8")
                    await conn.execute(sql)
                    await conn.execute(
                        "INSERT INTO schema_migrations (filename) VALUES ($1) ON CONFLICT (filename) DO NOTHING",
                        path.name,
                    )
                    logger.info("Applied migration %s", path.name)
            finally:
                await conn.execute("SELECT pg_advisory_unlock($1)", _MIGRATION_ADVISORY_LOCK_ID)

        if self.direct_dsn:
            clean_dsn, ssl_ctx, _ = prepare_asyncpg_dsn(self.direct_dsn)
            conn_kwargs: Dict[str, Any] = {"dsn": clean_dsn}
            if ssl_ctx is not None:
                conn_kwargs["ssl"] = ssl_ctx
            conn = await asyncpg.connect(**conn_kwargs)
            try:
                await _apply_on_conn(conn)
            finally:
                await conn.close()
            return
        async with self.pool.acquire() as conn:
            await _apply_on_conn(conn)

    @staticmethod
    def _row_to_dict(row: Optional[asyncpg.Record]) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        d = dict(row)
        for k in ("id", "user_id", "job_id"):
            if k in d and d[k] is not None:
                d[k] = str(d[k])
        for json_col in ("category_prefs", "summary_bullets", "payload_json"):
            if json_col in d and isinstance(d[json_col], str):
                try:
                    d[json_col] = json.loads(d[json_col])
                except Exception:
                    pass
        if "keyword_boosters" in d and d["keyword_boosters"] is None:
            d["keyword_boosters"] = []
        if "summary_bullets" in d and d["summary_bullets"] is None:
            d["summary_bullets"] = []
        if "category_prefs" in d and not isinstance(d["category_prefs"], dict):
            d["category_prefs"] = dict(DEFAULT_CATEGORY_PREFS)
        return d

    async def ensure_demo_user(self, email: str = "demo@mailsquish.local") -> Dict[str, Any]:
        existing = await self.get_user_by_email(email)
        if existing:
            return existing
        user = await self.create_user(
            email=email,
            display_name="Demo Inbox",
            last_history_id="1000",
            watch_expires_at=utcnow() + timedelta(days=5),
            telegram_chat_id="demo-chat",
        )
        await self.upsert_sender_rule(
            user["id"], "alerts@yourbank.example", "email", "super_important", label="My Bank"
        )
        await self.upsert_sender_rule(
            user["id"], "deals-noreply@shopspam.example", "domain", "always_skip", label="Promo Noise"
        )
        return user

    async def create_user(
        self,
        email: str,
        display_name: str = "",
        oauth_token_enc: Optional[bytes] = None,
        last_history_id: Optional[str] = None,
        watch_expires_at: Optional[datetime] = None,
        telegram_chat_id: Optional[str] = None,
        interests_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (
                    email, display_name, oauth_token_enc, last_history_id,
                    watch_expires_at, telegram_chat_id, interests_prompt
                ) VALUES ($1, $2, $3, $4, $5, $6, COALESCE($7, 'Job interviews, engineering opportunities, bank alerts, OTPs, flight tickets, and urgent personal messages.'))
                ON CONFLICT (email) DO UPDATE SET
                    oauth_token_enc = COALESCE(EXCLUDED.oauth_token_enc, users.oauth_token_enc),
                    last_history_id = COALESCE(EXCLUDED.last_history_id, users.last_history_id),
                    watch_expires_at = COALESCE(EXCLUDED.watch_expires_at, users.watch_expires_at),
                    telegram_chat_id = COALESCE(EXCLUDED.telegram_chat_id, users.telegram_chat_id),
                    updated_at = NOW()
                RETURNING *
                """,
                email.lower(),
                display_name,
                oauth_token_enc,
                last_history_id,
                watch_expires_at,
                telegram_chat_id,
                interests_prompt,
            )
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE id = $1::uuid", user_id)
        return self._row_to_dict(row)

    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE email = $1", email.lower())
        return self._row_to_dict(row)

    async def get_user_by_telegram_chat_id(self, chat_id: str) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM users WHERE telegram_chat_id = $1",
                str(chat_id),
            )
        return self._row_to_dict(row)

    async def set_user_gmail_needs_reconnect(self, user_id: str, value: bool) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET gmail_needs_reconnect = $2, updated_at = NOW() WHERE id = $1::uuid",
                user_id,
                bool(value),
            )

    async def update_user_history_id(self, user_id: str, history_id: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET last_history_id = $2, updated_at = NOW() WHERE id = $1::uuid",
                user_id,
                str(history_id),
            )

    async def update_user_oauth_token(self, user_id: str, oauth_token_enc: bytes) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET oauth_token_enc = $2, updated_at = NOW() WHERE id = $1::uuid",
                user_id,
                oauth_token_enc,
            )

    async def update_user_telegram_chat_id(self, user_id: str, chat_id: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET telegram_chat_id = $2, updated_at = NOW() WHERE id = $1::uuid",
                user_id,
                str(chat_id),
            )

    async def update_user_interests(self, user_id: str, interests_prompt: str) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "UPDATE users SET interests_prompt = $2, updated_at = NOW() WHERE id = $1::uuid RETURNING *",
                user_id,
                interests_prompt,
            )
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def update_user_settings(
        self, user_id: str, fields: Dict[str, Any]
    ) -> Dict[str, Any]:
        allowed_cols = (
            "safe_mode",
            "work_domain",
            "category_prefs",
            "keyword_boosters",
            "interests_prompt",
            "digest_enabled",
            "digest_hour",
            "user_timezone",
            "quiet_hours_enabled",
            "quiet_start_hour",
            "quiet_end_hour",
        )
        set_clauses: List[str] = []
        values: List[Any] = [user_id]
        idx = 2
        for col in allowed_cols:
            if col in fields:
                val = fields[col]
                if col == "category_prefs":
                    set_clauses.append(f"{col} = ${idx}::jsonb")
                    values.append(json.dumps(val))
                else:
                    set_clauses.append(f"{col} = ${idx}")
                    values.append(val)
                idx += 1
        if not set_clauses:
            existing = await self.get_user_by_id(user_id)
            return existing  # type: ignore[return-value]
        set_clauses.append("updated_at = NOW()")
        query = f"UPDATE users SET {', '.join(set_clauses)} WHERE id = $1::uuid RETURNING *"
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, *values)
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def set_user_pause(
        self, user_id: str, is_active: bool, paused_until: Optional[datetime]
    ) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET is_active = $2,
                    paused_until = $3,
                    updated_at = NOW()
                WHERE id = $1::uuid
                RETURNING *
                """,
                user_id,
                bool(is_active),
                paused_until,
            )
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def get_digest_eligible_users(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM users
                WHERE is_active = TRUE
                  AND (paused_until IS NULL OR paused_until <= NOW())
                  AND digest_enabled = TRUE
                  AND telegram_chat_id IS NOT NULL
                """
            )
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    async def update_last_digest_sent_at(
        self, user_id: str, sent_at: Optional[datetime] = None
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE users
                SET last_digest_sent_at = COALESCE($2, NOW()),
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                user_id,
                sent_at,
            )

    async def get_expiring_watches(self, hours: int = 48) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM users
                WHERE is_active = TRUE
                  AND oauth_token_enc IS NOT NULL
                  AND (
                    watch_expires_at IS NULL
                    OR watch_expires_at <= NOW() + make_interval(hours => $1)
                  )
                """,
                int(hours),
            )
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    async def update_user_watch_expiry(
        self, user_id: str, expires_at: datetime, history_id: Optional[str] = None
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE users
                SET watch_expires_at = $2,
                    last_history_id = COALESCE($3, last_history_id),
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                user_id,
                expires_at,
                str(history_id) if history_id is not None else None,
            )

    # -- Atomic Redis Helpers (GETDEL with Lua fallback) --
    async def _redis_getdel(self, key: str) -> Optional[str]:
        assert self.redis is not None
        try:
            return await self.redis.getdel(key)
        except Exception:
            return await self.redis.eval(_LUA_GETDEL, 1, key)  # type: ignore[misc]

    # -- Redis Sync Lock (token-owned + Lua release + burst dirty flag) --
    async def acquire_sync_lock(self, user_id: str, ttl_seconds: int = 20) -> Optional[str]:
        token = secrets.token_urlsafe(16)
        key = f"lock:sync:{user_id}"
        if self.redis is not None:
            result = await self.redis.set(key, token, nx=True, ex=ttl_seconds)
            return token if result else None
        now = time.monotonic()
        async with self._mem_lock:
            existing = self._mem_redis_locks.get(key)
            if existing and existing[1] > now:
                return None
            self._mem_redis_locks[key] = (token, now + ttl_seconds)  # type: ignore[assignment]
            return token

    async def release_sync_lock(self, user_id: str, lock_token: Optional[str]) -> bool:
        if not lock_token:
            return False
        key = f"lock:sync:{user_id}"
        if self.redis is not None:
            res = await self.redis.eval(_LUA_RELEASE_LOCK, 1, key, lock_token)
            return bool(res)
        async with self._mem_lock:
            existing = self._mem_redis_locks.get(key)
            if isinstance(existing, tuple) and existing[0] == lock_token:
                self._mem_redis_locks.pop(key, None)
                return True
            return False

    async def mark_sync_dirty(self, user_id: str, ttl_seconds: int = 60) -> None:
        if self.redis is not None:
            try:
                await self.redis.set(f"sync:dirty:{user_id}", "1", ex=ttl_seconds)
                return
            except Exception as exc:
                logger.warning("Redis mark_sync_dirty failed: %s", exc)
        async with self._mem_lock:
            self._mem_redis_locks[f"dirty:{user_id}"] = time.monotonic() + ttl_seconds

    async def consume_sync_dirty(self, user_id: str) -> bool:
        if self.redis is not None:
            try:
                val = await self._redis_getdel(f"sync:dirty:{user_id}")
                return val is not None
            except Exception as exc:
                logger.warning("Redis consume_sync_dirty failed: %s", exc)
                return False
        now = time.monotonic()
        async with self._mem_lock:
            exp = self._mem_redis_locks.pop(f"dirty:{user_id}", 0.0)
            return isinstance(exp, (int, float)) and exp > now

    async def check_rate_limit(
        self, key: str, limit: int, window_seconds: int = 60
    ) -> Tuple[bool, int]:
        if self.redis is not None:
            try:
                now_ms = int(time.time() * 1000)
                window_start = now_ms - (window_seconds * 1000)
                rk = f"rl:{key}"
                member = f"{now_ms}-{secrets.token_hex(4)}"
                pipe = self.redis.pipeline(transaction=True)
                pipe.zremrangebyscore(rk, 0, window_start)
                pipe.zcard(rk)
                pipe.zadd(rk, {member: now_ms})
                pipe.expire(rk, window_seconds + 5)
                results = await pipe.execute()
                count_before = int(results[1])
                if count_before >= limit:
                    await self.redis.zrem(rk, member)
                    return False, max(1, window_seconds)
                return True, 0
            except Exception as exc:
                logger.warning("Redis rate-limit check failed open: %s", exc)
                return True, 0
        return True, 0

    async def save_telegram_link_token(
        self, token: str, user_id: str, ttl_seconds: int = 900
    ) -> None:
        if self.redis is not None:
            await self.redis.set(f"tg_link:{token}", user_id, ex=ttl_seconds)
            return
        async with self._mem_lock:
            self._mem_tg_link_tokens[token] = (user_id, time.monotonic() + ttl_seconds)

    async def consume_telegram_link_token(self, token: str) -> Optional[str]:
        if self.redis is not None:
            return await self._redis_getdel(f"tg_link:{token}")
        now = time.monotonic()
        async with self._mem_lock:
            entry = self._mem_tg_link_tokens.pop(token, None)
            if not entry or entry[1] <= now:
                return None
            return entry[0]

    # -- Sender Rules + Resilient Redis Cache --
    async def list_sender_rules(self, user_id: str) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM sender_rules WHERE user_id = $1::uuid ORDER BY created_at DESC",
                user_id,
            )
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    async def get_cached_sender_rules(self, user_id: str) -> List[Dict[str, Any]]:
        if self.redis is not None:
            cache_key = f"rules:{user_id}"
            try:
                cached = await self.redis.get(cache_key)
                if cached:
                    return json.loads(cached)
            except Exception as exc:
                logger.warning("Redis rules cache read failed; falling back to Postgres: %s", exc)
            rules = await self.list_sender_rules(user_id)
            try:
                serializable = [
                    {**r, "created_at": r["created_at"].isoformat() if isinstance(r["created_at"], datetime) else r["created_at"]}
                    for r in rules
                ]
                await self.redis.set(cache_key, json.dumps(serializable), ex=300)
            except Exception as exc:
                logger.warning("Redis rules cache write failed: %s", exc)
            return rules
        now = time.monotonic()
        async with self._mem_lock:
            cached_mem = self._mem_rules_cache.get(user_id)
            if cached_mem and cached_mem[1] > now:
                return [dict(r) for r in cached_mem[0]]
        rules = await self.list_sender_rules(user_id)
        async with self._mem_lock:
            self._mem_rules_cache[user_id] = (rules, now + 300.0)
        return rules

    async def invalidate_rules_cache(self, user_id: str) -> None:
        if self.redis is not None:
            try:
                await self.redis.delete(f"rules:{user_id}")
            except Exception as exc:
                logger.warning("Redis rules cache invalidate failed: %s", exc)
            return
        async with self._mem_lock:
            self._mem_rules_cache.pop(user_id, None)

    async def is_rules_cache_populated(self, user_id: str) -> bool:
        if self.redis is not None:
            return bool(await self.redis.exists(f"rules:{user_id}"))
        now = time.monotonic()
        async with self._mem_lock:
            cached_mem = self._mem_rules_cache.get(user_id)
            return bool(cached_mem and cached_mem[1] > now)

    async def upsert_sender_rule(
        self,
        user_id: str,
        pattern: str,
        pattern_type: str,
        action: str,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm_action = normalize_rule_action(action)
        norm_pattern = normalize_rule_pattern(pattern, pattern_type)
        clean_label = (label.strip() or None) if label is not None else None
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO sender_rules (user_id, pattern, pattern_type, action, label)
                VALUES ($1::uuid, $2, $3, $4, $5)
                ON CONFLICT (user_id, pattern) DO UPDATE SET
                    pattern_type = EXCLUDED.pattern_type,
                    action = EXCLUDED.action,
                    label = COALESCE(EXCLUDED.label, sender_rules.label)
                RETURNING *
                """,
                user_id,
                norm_pattern,
                pattern_type,
                norm_action,
                clean_label,
            )
        await self.invalidate_rules_cache(user_id)
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def delete_sender_rule(self, user_id: str, rule_id: str) -> bool:
        async with self.pool.acquire() as conn:
            res = await conn.execute(
                "DELETE FROM sender_rules WHERE user_id = $1::uuid AND id = $2::uuid",
                user_id,
                rule_id,
            )
        await self.invalidate_rules_cache(user_id)
        return res.endswith(" 1")

    # -- Email Jobs Durable Queue --
    async def enqueue_email_job(
        self,
        user_id: str,
        gmail_message_id: str,
        history_id: Optional[str] = None,
        payload_json: Optional[Dict[str, Any]] = None,
        max_attempts: int = 5,
    ) -> bool:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO email_jobs (
                    user_id, gmail_message_id, history_id, payload_json, max_attempts
                ) VALUES ($1::uuid, $2, $3, $4::jsonb, $5)
                ON CONFLICT (user_id, gmail_message_id) DO NOTHING
                RETURNING id
                """,
                user_id,
                gmail_message_id,
                str(history_id) if history_id is not None else None,
                json.dumps(payload_json) if payload_json is not None else None,
                max_attempts,
            )
        return row is not None

    async def enqueue_batch_and_update_cursor(
        self,
        user_id: str,
        message_ids: List[str],
        new_history_id: Optional[str] = None,
        max_attempts: int = 5,
    ) -> int:
        inserted = 0
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                for mid in message_ids:
                    row = await conn.fetchrow(
                        """
                        INSERT INTO email_jobs (user_id, gmail_message_id, history_id, max_attempts)
                        VALUES ($1::uuid, $2, $3, $4)
                        ON CONFLICT (user_id, gmail_message_id) DO NOTHING
                        RETURNING id
                        """,
                        user_id,
                        mid,
                        str(new_history_id) if new_history_id is not None else None,
                        max_attempts,
                    )
                    if row is not None:
                        inserted += 1
                if new_history_id is not None:
                    await conn.execute(
                        "UPDATE users SET last_history_id = $2, updated_at = NOW() WHERE id = $1::uuid",
                        user_id,
                        str(new_history_id),
                    )
        return inserted

    async def claim_jobs(self, limit: int = 1) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(
                    """
                    WITH cte AS (
                        SELECT id
                        FROM email_jobs
                        WHERE status = 'pending'
                          AND next_run_at <= NOW()
                        ORDER BY next_run_at ASC, created_at ASC
                        FOR UPDATE SKIP LOCKED
                        LIMIT $1
                    )
                    UPDATE email_jobs AS j
                    SET status = 'processing',
                        locked_at = NOW(),
                        updated_at = NOW()
                    FROM cte
                    WHERE j.id = cte.id
                    RETURNING j.*
                    """,
                    limit,
                )
        result = []
        for r in rows:
            d = self._row_to_dict(r)
            if d and isinstance(d.get("payload_json"), str):
                d["payload_json"] = json.loads(d["payload_json"])
            if d:
                result.append(d)
        return result

    async def claim_job_by_id(
        self, job_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE email_jobs
                SET status = 'processing',
                    locked_at = NOW(),
                    updated_at = NOW()
                WHERE id = $1::uuid
                  AND user_id = $2::uuid
                  AND status = 'pending'
                RETURNING *
                """,
                job_id,
                user_id,
            )
        d = self._row_to_dict(row)
        if d and isinstance(d.get("payload_json"), str):
            d["payload_json"] = json.loads(d["payload_json"])
        return d

    async def reclaim_stale_jobs(self, stale_after_seconds: int = 300) -> int:
        async with self.pool.acquire() as conn:
            res = await conn.execute(
                """
                UPDATE email_jobs
                SET status = CASE
                        WHEN attempts + 1 >= max_attempts THEN 'dlq'
                        ELSE 'pending'
                    END,
                    attempts = attempts + 1,
                    next_run_at = CASE
                        WHEN attempts + 1 >= max_attempts THEN next_run_at
                        ELSE NOW() + INTERVAL '30 seconds'
                    END,
                    locked_at = NULL,
                    last_error = CASE
                        WHEN attempts + 1 >= max_attempts THEN 'Visibility timeout exceeded (worker crash/restart)'
                        ELSE 'Reclaimed after visibility timeout'
                    END,
                    updated_at = NOW()
                WHERE status = 'processing'
                  AND locked_at < NOW() - make_interval(secs => $1)
                """,
                int(stale_after_seconds),
            )
        parts = res.split()
        try:
            return int(parts[-1]) if parts else 0
        except ValueError:
            return 0

    async def mark_job_done(self, job_id: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE email_jobs SET status = 'done', locked_at = NULL, updated_at = NOW() WHERE id = $1::uuid",
                job_id,
            )

    async def reschedule_job(
        self, job_id: str, attempts: int, delay_seconds: float, error: str
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE email_jobs
                SET status = 'pending',
                    attempts = $2,
                    next_run_at = NOW() + ($3 || ' seconds')::INTERVAL,
                    locked_at = NULL,
                    last_error = $4,
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                job_id,
                attempts,
                str(delay_seconds),
                error,
            )

    async def mark_job_dlq(self, job_id: str, attempts: int, error: str) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE email_jobs
                SET status = 'dlq',
                    attempts = $2,
                    locked_at = NULL,
                    last_error = $3,
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                job_id,
                attempts,
                error,
            )

    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM email_jobs WHERE id = $1::uuid", job_id)
        return self._row_to_dict(row)

    async def list_jobs(
        self, status: Optional[str] = None, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if status and user_id:
                rows = await conn.fetch(
                    "SELECT * FROM email_jobs WHERE status = $1 AND user_id = $2::uuid ORDER BY created_at DESC",
                    status,
                    user_id,
                )
            elif status:
                rows = await conn.fetch(
                    "SELECT * FROM email_jobs WHERE status = $1 ORDER BY created_at DESC",
                    status,
                )
            elif user_id:
                rows = await conn.fetch(
                    "SELECT * FROM email_jobs WHERE user_id = $1::uuid ORDER BY created_at DESC",
                    user_id,
                )
            else:
                rows = await conn.fetch("SELECT * FROM email_jobs ORDER BY created_at DESC")
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    # -- Processed Emails --
    async def save_processed_email(self, record: Dict[str, Any]) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO processed_emails (
                    user_id, job_id, gmail_message_id, sender, subject, snippet,
                    stage_resolved, bucket, confidence, summary, summary_bullets,
                    action_needed, reason, llm_provider, latency_ms, gmail_action,
                    user_override, included_in_digest, deferred_alert
                ) VALUES (
                    $1::uuid, $2::uuid, $3, $4, $5, $6,
                    $7, $8, $9, $10, $11::jsonb,
                    $12, $13, $14, $15, $16,
                    $17, $18, $19
                )
                ON CONFLICT (user_id, gmail_message_id) DO NOTHING
                RETURNING *
                """,
                record["user_id"],
                record.get("job_id"),
                record["gmail_message_id"],
                record["sender"],
                record["subject"],
                record.get("snippet", ""),
                record["stage_resolved"],
                record["bucket"],
                float(record["confidence"]),
                record["summary"],
                json.dumps(list(record.get("summary_bullets") or [])),
                record.get("action_needed"),
                record.get("reason", ""),
                record.get("llm_provider"),
                int(record.get("latency_ms", 0)),
                record.get("gmail_action", "left_in_inbox"),
                record.get("user_override"),
                bool(record.get("included_in_digest", False)),
                bool(record.get("deferred_alert", False)),
            )
            if row is None:
                row = await conn.fetchrow(
                    "SELECT * FROM processed_emails WHERE user_id = $1::uuid AND gmail_message_id = $2",
                    record["user_id"],
                    record["gmail_message_id"],
                )
        return self._row_to_dict(row)  # type: ignore[return-value]

    async def get_processed_by_message_id(
        self, gmail_message_id: str, user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if user_id:
                row = await conn.fetchrow(
                    "SELECT * FROM processed_emails WHERE user_id = $1::uuid AND gmail_message_id = $2",
                    user_id,
                    gmail_message_id,
                )
            else:
                row = await conn.fetchrow(
                    "SELECT * FROM processed_emails WHERE gmail_message_id = $1",
                    gmail_message_id,
                )
        return self._row_to_dict(row)

    async def get_processed_by_id(
        self, processed_id: str, user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if user_id is not None:
                row = await conn.fetchrow(
                    "SELECT * FROM processed_emails WHERE id = $1::uuid AND user_id = $2::uuid",
                    processed_id,
                    user_id,
                )
            else:
                row = await conn.fetchrow(
                    "SELECT * FROM processed_emails WHERE id = $1::uuid", processed_id
                )
        return self._row_to_dict(row)

    async def list_processed_emails(
        self, user_id: str, bucket: Optional[str] = None, limit: int = 100
    ) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if bucket:
                rows = await conn.fetch(
                    """
                    SELECT * FROM processed_emails
                    WHERE user_id = $1::uuid AND bucket = $2
                    ORDER BY created_at DESC LIMIT $3
                    """,
                    user_id,
                    bucket,
                    limit,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT * FROM processed_emails
                    WHERE user_id = $1::uuid
                    ORDER BY created_at DESC LIMIT $2
                    """,
                    user_id,
                    limit,
                )
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    async def set_user_override(
        self, user_id: str, gmail_message_id: str, override: str
    ) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE processed_emails
                SET user_override = $3,
                    bucket = CASE
                        WHEN $3 IN ('vip', 'super_important') THEN 'urgent'
                        WHEN $3 IN ('mute', 'always_skip', 'skip') THEN 'useless'
                        WHEN $3 IN ('not_important', 'not_imp', 'keep_inbox', 'daily_summary', 'wrong') THEN 'interesting'
                        ELSE bucket
                    END,
                    gmail_action = CASE
                        WHEN $3 IN ('vip', 'super_important') THEN 'rescued_to_vip'
                        WHEN $3 IN ('mute', 'always_skip', 'skip') THEN 'archived_ai_filtered'
                        WHEN $3 = 'keep_inbox' THEN 'moved_to_inbox'
                        ELSE gmail_action
                    END
                WHERE user_id = $1::uuid AND gmail_message_id = $2
                RETURNING *
                """,
                user_id,
                gmail_message_id,
                override,
            )
        return self._row_to_dict(row)

    async def move_processed_email(
        self, user_id: str, processed_id: str, destination: str, gmail_action: str
    ) -> Optional[Dict[str, Any]]:
        new_override = "moved_to_inbox" if destination == "inbox" else "moved_to_cleaned"
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE processed_emails
                SET gmail_action = $3,
                    user_override = $4,
                    bucket = CASE
                        WHEN $5 = 'inbox' AND bucket = 'useless' THEN 'interesting'
                        WHEN $5 = 'cleaned' THEN 'useless'
                        ELSE bucket
                    END
                WHERE id = $1::uuid AND user_id = $2::uuid
                RETURNING *
                """,
                processed_id,
                user_id,
                gmail_action,
                new_override,
                destination,
            )
        return self._row_to_dict(row)

    async def get_pending_digest_emails(
        self, user_id: str, since_dt: datetime
    ) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM processed_emails
                WHERE user_id = $1::uuid
                  AND included_in_digest = FALSE
                  AND created_at >= $2
                  AND (bucket IN ('interesting', 'useless') OR deferred_alert = TRUE)
                ORDER BY created_at DESC
                """,
                user_id,
                since_dt,
            )
        return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    async def mark_emails_digested(
        self, user_id: str, email_ids: List[str]
    ) -> None:
        if not email_ids:
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE processed_emails
                SET included_in_digest = TRUE
                WHERE user_id = $1::uuid
                  AND id = ANY($2::uuid[])
                """,
                user_id,
                email_ids,
            )

    async def mark_telegram_sent(
        self, user_id: str, gmail_message_id: str, sent_at: Optional[datetime] = None
    ) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE processed_emails
                SET telegram_sent_at = COALESCE($3, NOW())
                WHERE user_id = $1::uuid AND gmail_message_id = $2
                """,
                user_id,
                gmail_message_id,
                sent_at,
            )

    async def get_overview_counts(self, user_id: str) -> Dict[str, int]:
        async with self.pool.acquire() as conn:
            pe = await conn.fetchrow(
                """
                SELECT
                    COUNT(*)::int AS total,
                    COUNT(*) FILTER (WHERE stage_resolved = 'stage1')::int AS stage1,
                    COUNT(*) FILTER (WHERE stage_resolved = 'stage2')::int AS stage2,
                    COUNT(*) FILTER (WHERE bucket IN ('urgent', 'interesting'))::int AS rescued,
                    COUNT(*) FILTER (WHERE bucket = 'useless')::int AS filtered,
                    COUNT(*) FILTER (WHERE bucket = 'uncertain')::int AS uncertain
                FROM processed_emails
                WHERE user_id = $1::uuid
                """,
                user_id,
            )
            jb = await conn.fetchrow(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'pending')::int AS pending_jobs,
                    COUNT(*) FILTER (WHERE status = 'dlq')::int AS dlq_jobs
                FROM email_jobs
                WHERE user_id = $1::uuid
                """,
                user_id,
            )
        return {
            "total": int(pe["total"]) if pe else 0,
            "stage1": int(pe["stage1"]) if pe else 0,
            "stage2": int(pe["stage2"]) if pe else 0,
            "rescued": int(pe["rescued"]) if pe else 0,
            "filtered": int(pe["filtered"]) if pe else 0,
            "uncertain": int(pe["uncertain"]) if pe else 0,
            "pending_jobs": int(jb["pending_jobs"]) if jb else 0,
            "dlq_jobs": int(jb["dlq_jobs"]) if jb else 0,
        }

    # -- Redis Circuit Breaker State (atomic + HALF_OPEN single-probe lock) --
    async def acquire_circuit_probe_lock(
        self, provider: str, ttl_seconds: int = 15
    ) -> Optional[str]:
        token = secrets.token_urlsafe(12)
        if self.redis is not None:
            try:
                ok = await self.redis.set(f"cb:{provider}:probe_lock", token, nx=True, ex=ttl_seconds)
                return token if ok else None
            except Exception as exc:
                logger.warning("Redis probe_lock failed: %s", exc)
                return None
        return token

    async def release_circuit_probe_lock(
        self, provider: str, lock_token: Optional[str]
    ) -> None:
        if not lock_token or self.redis is None:
            return
        try:
            await self.redis.eval(_LUA_RELEASE_LOCK, 1, f"cb:{provider}:probe_lock", lock_token)
        except Exception as exc:
            logger.warning("Redis probe_lock release failed: %s", exc)

    async def get_circuit(self, provider: str) -> CircuitRecord:
        if self.redis is not None:
            state_key = f"cb:{provider}:state"
            fail_key = f"cb:{provider}:failures"
            open_key = f"cb:{provider}:open_until"
            state = await self.redis.get(state_key) or "CLOSED"
            failures = int(await self.redis.get(fail_key) or 0)
            open_until = float(await self.redis.get(open_key) or 0.0)
            if state == "OPEN" and time.time() >= open_until:
                state = "HALF_OPEN"
                await self.redis.set(state_key, "HALF_OPEN")
            return CircuitRecord(state=state, consecutive_failures=failures, open_until=open_until)  # type: ignore[arg-type]
        now = time.monotonic()
        async with self._mem_lock:
            rec = self._mem_circuits.get(provider)
            if rec is None:
                return CircuitRecord(state="CLOSED", consecutive_failures=0, open_until=0.0)
            if rec.state == "OPEN" and rec.open_until <= now:
                rec.state = "HALF_OPEN"
            return CircuitRecord(
                state=rec.state,
                consecutive_failures=rec.consecutive_failures,
                open_until=rec.open_until,
            )

    async def get_circuit_retry_after(self, provider: str) -> int:
        if self.redis is not None:
            open_until = float(await self.redis.get(f"cb:{provider}:open_until") or 0.0)
            return max(0, int(open_until - time.time()))
        rec = await self.get_circuit(provider)
        if rec.state != "OPEN":
            return 0
        return max(0, int(rec.open_until - time.monotonic()))

    async def record_circuit_success(self, provider: str) -> None:
        if self.redis is not None:
            await self.redis.set(f"cb:{provider}:state", "CLOSED")
            await self.redis.set(f"cb:{provider}:failures", 0)
            await self.redis.delete(f"cb:{provider}:open_until")
            return
        async with self._mem_lock:
            self._mem_circuits[provider] = CircuitRecord(
                state="CLOSED", consecutive_failures=0, open_until=0.0
            )

    async def trip_circuit_open(self, provider: str, open_seconds: int) -> None:
        if self.redis is not None:
            await self.redis.set(f"cb:{provider}:state", "OPEN")
            await self.redis.set(f"cb:{provider}:open_until", str(time.time() + open_seconds))
            await self.redis.incr(f"cb:{provider}:failures")
            return
        async with self._mem_lock:
            existing = self._mem_circuits.get(provider, CircuitRecord())
            existing.state = "OPEN"
            existing.consecutive_failures = max(existing.consecutive_failures + 1, 1)
            existing.open_until = time.monotonic() + open_seconds
            self._mem_circuits[provider] = existing

    async def record_circuit_failure(
        self, provider: str, threshold: int, open_seconds: int
    ) -> CircuitState:
        if self.redis is not None:
            current = await self.get_circuit(provider)
            failures = int(await self.redis.incr(f"cb:{provider}:failures"))
            if current.state == "HALF_OPEN" or failures >= threshold:
                await self.redis.set(f"cb:{provider}:state", "OPEN")
                await self.redis.set(f"cb:{provider}:open_until", str(time.time() + open_seconds))
                return "OPEN"
            return current.state
        async with self._mem_lock:
            rec = self._mem_circuits.get(provider, CircuitRecord())
            rec.consecutive_failures += 1
            if rec.state == "HALF_OPEN" or rec.consecutive_failures >= threshold:
                rec.state = "OPEN"
                rec.open_until = time.monotonic() + open_seconds
            self._mem_circuits[provider] = rec
            return rec.state

    async def reset_all_circuits(self) -> None:
        for p in ("groq", "gemini", "cloudflare"):
            await self.record_circuit_success(p)


def create_store(settings: Settings):
    """Factory returning InMemoryDemoStore when configured, else a PostgresRedisStore coroutine."""
    if settings.use_in_memory_demo_store:
        return InMemoryDemoStore()
    return PostgresRedisStore.create(settings)
