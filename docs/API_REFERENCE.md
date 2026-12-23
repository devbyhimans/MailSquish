# MailSquish — API Reference

All routes below are verified directly against `backend/app/main.py` (`v2.1.0`) and `backend/app/routers/{auth,webhooks,cron,emails,settings}.py`.

- **Direct Backend Base URL:** `https://your-backend.onrender.com` (local: `http://localhost:8000`)
- **Via Vercel First-Party Proxy (`BACKEND_INTERNAL_URL` set in `frontend/next.config.ts`):**
  - `/api/v1/:path*` → `${BACKEND_INTERNAL_URL}/api/:path*`
  - `/auth/:path*` → `${BACKEND_INTERNAL_URL}/auth/:path*`
  - `/health` → `${BACKEND_INTERNAL_URL}/health`
- **Response Header:** Every response includes `X-Request-ID` for structured JSON log correlation.
- **Rate Limits (Redis Sliding Window):**
  - Authenticated `/api/*`: **`60` / min / user** (`API_RATE_LIMIT_PER_MINUTE`)
  - `POST /api/preview-recent`: **`10` / min / user** (`PREVIEW_RATE_LIMIT_PER_MINUTE`)
  - `/auth/google` & `/auth/google/callback`: **`20` / min / IP** (`AUTH_RATE_LIMIT_PER_MINUTE`)
  - Exceeded limits return `HTTP 429` with `Retry-After`.

---

## 1. Health & Meta

### `GET /` · `HEAD /`
Public uptime probe (used by Render health checks).
- **Auth:** None
- **Response `200`:**
  ```json
  { "status": "ok", "service": "mailsquish-api", "health": "/health" }
  ```

### `GET /health`
Returns service readiness and active storage mode (no secrets exposed).
- **Auth:** None
- **Response `200`:**
  ```json
  {
    "status": "ok",
    "service": "mailsquish-api",
    "demo_mode": false,
    "store_type": "neon_postgres_redis",
    "embedded_worker": true,
    "neon_branch": "production"
  }
  ```

---

## 2. Authentication (`routers/auth.py`)

### `GET /auth/google`
Initiates Google OAuth 2.0 with `access_type=offline`, `prompt=consent`, `include_granted_scopes=true`, and scopes `openid email profile https://www.googleapis.com/auth/gmail.modify`.
- **Auth:** None (IP rate-limited `20/min`)
- **Response `302`:** Redirects to Google consent screen and sets `HttpOnly` cookie `oauth_state` (10-min TTL).

### `GET /auth/google/callback`
Validates CSRF `oauth_state` via `hmac.compare_digest()`, exchanges `code` for tokens, preserves existing `refresh_token` if Google omits it on re-login, encrypts tokens with AES-256-GCM, upserts `users`, clears `gmail_needs_reconnect = FALSE`, ensures `MailSquish/Cleaned` label & `users.watch` (best-effort), clears `oauth_state`, and sets `mailsquish_session` (`HttpOnly`, HS256, 7-day TTL).
- **Query params:** `code`, `state`, optional `error`
- **Errors:** `400` on missing/mismatched `state` or OAuth error; `429` on IP rate limit.
- **Response `302`:** Redirects to `${FRONTEND_URL}/`.

### `GET /auth/me`
Returns the authenticated user's profile and Product V2 preferences. Never returns raw or encrypted OAuth tokens.
- **Auth:** Session cookie (`401` if unauthenticated)
- **Response `200`:**
  ```json
  {
    "id": "uuid",
    "email": "user@example.com",
    "display_name": "Alex",
    "interests_prompt": "Job interviews, bank alerts, flight tickets",
    "gmail_connected": true,
    "gmail_needs_reconnect": false,
    "telegram_connected": true,
    "watch_expires_at": "2026-12-28T03:17:00+00:00",
    "is_active": true,
    "safe_mode": true,
    "paused_until": null,
    "work_domain": "company.com, college.edu",
    "category_prefs": {
      "work": "instant",
      "jobs": "instant",
      "banks": "instant",
      "travel": "instant",
      "shopping": "daily_summary",
      "newsletters": "auto_skip"
    },
    "keyword_boosters": ["interview", "offer letter"],
    "digest_enabled": true,
    "digest_hour": 19,
    "user_timezone": "Asia/Kolkata",
    "quiet_hours_enabled": false,
    "quiet_start_hour": 23,
    "quiet_end_hour": 8,
    "last_digest_sent_at": null
  }
  ```

### `POST /auth/logout`
Clears the `mailsquish_session` cookie.
- **Auth:** None
- **Response `200`:** `{ "ok": true }`

### `POST /auth/demo-login`
Issues a signed session cookie for the seeded demo user. **Disabled (`404`) when `DEMO_MODE=false`.**
- **Auth:** None (`DEMO_MODE=true` only)
- **Response `200`:** `{ "ok": true, "user": { ... } }`

---

## 3. Consumer Product & User APIs (`routers/emails.py`, `routers/settings.py`)

All routes in this section require a valid `mailsquish_session` cookie (`Depends(get_current_user)`). Every SQL query is strictly scoped to the authenticated `user_id`.

### `GET /api/overview`
Returns SQL-aggregated counts (`COUNT(*) FILTER`), provider health, and the 25 most recent processed emails for the user.
- **Response `200`:**
  ```json
  {
    "total_processed": 12,
    "stage1_count": 5,
    "stage2_count": 7,
    "stage1_hit_rate": 41.7,
    "rescued_count": 6,
    "filtered_count": 5,
    "uncertain_count": 1,
    "pending_jobs": 0,
    "dlq_jobs": 0,
    "providers": [],
    "recent_emails": [
      {
        "id": "uuid",
        "gmail_message_id": "18f...",
        "sender": "Recruiter <hr@acme.example>",
        "subject": "Interview Invite",
        "snippet": "Can we schedule a 45-min call on Thursday?",
        "stage_resolved": "stage2",
        "bucket": "urgent",
        "confidence": 0.94,
        "summary": "Interview invitation for Thursday at 3 PM.",
        "summary_bullets": ["45-min backend interview proposed for Thu 3 PM."],
        "action_needed": "Reply requested",
        "reason": "Matches your priority for job interviews.",
        "llm_provider": "groq",
        "latency_ms": 420,
        "gmail_action": "left_in_inbox",
        "user_override": null,
        "included_in_digest": false,
        "deferred_alert": false,
        "created_at": "2026-12-22T01:00:00+00:00"
      }
    ]
  }
  ```

### `GET /api/processed-emails`
Lists processed emails for the authenticated user.
- **Query params:** optional `bucket` (`urgent | interesting | useless | uncertain`), `limit` (`1`–`200`, default `50`)
- **Response `200`:** Array of `ProcessedEmailOut` objects.

### `POST /api/emails/{email_id}/move`
Moves an email between `inbox` and `cleaned` via safe Gmail `messages.modify` (with `401` token refresh retry; never deletes) and updates Postgres. Sets `gmail_needs_reconnect = TRUE` and returns `401` if Google revoked access.
- **Request body:** `{ "destination": "inbox" }` *(Allowed: `"inbox"` or `"cleaned"`)*
- **Response `200`:** `{ "ok": true, "email": { ... } }` (`404` if not found for this user).

### `POST /api/processed-emails/{processed_id}/rescue`
Legacy rescue endpoint: moves the email back to Gmail `INBOX` (with `401` token refresh retry), upserts a `super_important` sender rule, and sets `user_override = "super_important"`.
- **Response `200`:** `{ "ok": true, "email": { ... }, "rule": { ... } }`

### `PUT /api/settings`
Partially or fully updates user preferences. Accepts `interests_prompt` (and alias `interest_prompt`). `work_domain` accepts comma-separated domains (normalized, deduplicated, up to 15 domains).
- **Request body (all fields optional):**
  ```json
  {
    "safe_mode": true,
    "work_domain": "company.com, college.edu",
    "category_prefs": {
      "work": "instant",
      "jobs": "instant",
      "banks": "instant",
      "travel": "instant",
      "shopping": "daily_summary",
      "newsletters": "auto_skip"
    },
    "keyword_boosters": ["interview", "offer letter", "deadline"],
    "interests_prompt": "Always highlight messages from my landlord.",
    "digest_enabled": true,
    "digest_hour": 19,
    "user_timezone": "Asia/Kolkata",
    "quiet_hours_enabled": true,
    "quiet_start_hour": 23,
    "quiet_end_hour": 8
  }
  ```
- **Response `200`:** Updated safe user object (`400` on invalid IANA timezone).

### `GET /api/settings/interests` · `PUT /api/settings/interests`
Legacy single-field read/update for `interests_prompt`.

### `POST /api/pause`
Pauses or resumes inbox sorting and notifications.
- **Request body:** `{ "mode": "1h" }` *(Allowed: `"1h"`, `"tomorrow"` [8:00 AM local], `"indefinite"`, `"resume"`)*
- **Response `200`:** Updated safe user object.

### `POST /api/preview-recent`
Strictly **read-only** dry run across the latest 5 Gmail Inbox messages (or 5 realistic samples when in `DEMO_MODE` / disconnected). Performs zero database writes, zero Gmail label changes, and zero Telegram alerts. Rate-limited to `10/min/user`.
- **Response `200`:**
  ```json
  {
    "source": "gmail",
    "safe_mode": true,
    "items": [
      {
        "gmail_message_id": "18f...",
        "sender": "Weekly Digest <news@example.com>",
        "subject": "Issue #42",
        "snippet": "...",
        "bucket": "useless",
        "summary": "Newsletter or automated update: Issue #42",
        "summary_bullets": ["Routine mailing list or bulk update."],
        "action_needed": null,
        "reason": "Marked as bulk automated mail (bulk).",
        "would_clean": true,
        "safe_mode": true
      }
    ]
  }
  ```

### `GET /api/rules`
Lists all 4-tier sender/domain rules for the authenticated user.
- **Response `200`:** Array of `{ id, pattern, pattern_type, action, label, created_at }`.

### `POST /api/rules`
Upserts a 4-tier People & Companies rule and invalidates the user's Redis rule cache. Leading `@` is stripped automatically; legacy `vip`/`mute` normalize to `super_important`/`always_skip`.
- **Request body:**
  ```json
  {
    "pattern": "company.com",
    "pattern_type": "domain",
    "action": "super_important",
    "label": "My Team"
  }
  ```
- **Response `200`:** Created/updated rule object.

### `DELETE /api/rules/{rule_id}`
Deletes a rule owned by the authenticated user and invalidates the Redis rule cache.
- **Response `200`:** `{ "deleted": true }` (`404` if not found for this user).

### `GET /api/telegram/link-url`
Creates a 15-minute single-use cryptographically random token (`secrets.token_urlsafe(24)`) in Redis and returns a 1-click Telegram deep link (`https://t.me/<bot>?start=<token>`).
- **Response `200`:**
  ```json
  {
    "url": "https://t.me/your_bot?start=abc123...",
    "bot_username": "your_bot",
    "expires_in_seconds": 900
  }
  ```

### `GET /api/router/health`
Returns per-provider circuit breaker status (`CLOSED` / `OPEN` / `HALF_OPEN`), consecutive failure counts, retry-after cooldown, and configured model IDs.

---

## 4. Demo-Only Sandbox Route

### `POST /api/simulate-email`
Injects a preset (`bank_alert`, `recruiter_interview`, `saas_newsletter`, `prompt_injection`) or custom email through the real queue + pipeline using tenant-scoped `process_job_by_id(job_id, user_id)`.
- **Auth:** Session cookie (**Disabled — returns `404` when `DEMO_MODE=false`**)

---

## 5. Webhooks (`routers/webhooks.py`)

### `POST /webhooks/gmail`
Google Cloud Pub/Sub push receiver.
- **Auth:** `Authorization: Bearer <OIDC JWT>` verified **locally** via cached RS256 Google JWKS (`PyJWKClient` in `asyncio.to_thread()`; bypassed only when `DEMO_MODE=true`).
- **Behavior:** Acquires token-owned Lua lock (`lock:sync:{user_id}`, TTL `20s`), loops up to 3 passes while `sync:dirty:{user_id}` is set, calls paginated `history.list` (up to `20` pages; `404` fallback to `messages.list(q="newer_than:1d", maxResults=25)`), atomically enqueues jobs + updates cursor, and calls `notify_worker()`.
- **Body:** `{ "message": { "data": "<base64url JSON with emailAddress, historyId>" }, "subscription": "..." }`
- **Response `200`:** `{ "status": "accepted" | "coalesced" | "ignored", "enqueued": 2, "used_fallback": false, "history_id": "..." }`

### `POST /webhooks/telegram`
Receives Telegram `/start <single-use-token>` linking messages (raw email arguments are explicitly rejected) and inline feedback callbacks (`fb:not_imp:{msg_id}`, `fb:skip:{msg_id}`, plus legacy `fb:vip:`, `fb:mute:`, `fb:wrong:`).
- **Auth:** Constant-time `X-Telegram-Bot-Api-Secret-Token` matching `TELEGRAM_WEBHOOK_SECRET` (fails closed when `DEMO_MODE=false`).
- **Ownership:** Callbacks require `callback_query.message.chat.id` and resolve the owner strictly by `telegram_chat_id` before scoped lookup (returns `{"ok": false, "error": "unauthorized"}` on mismatch).
- **Response `200`:** `{ "ok": true, ... }`

---

## 6. Internal Cron & Admin Endpoints (`routers/cron.py`)

All routes below strictly require **`X-Cron-Secret`** verified with constant-time `hmac.compare_digest()` (`403` on missing/wrong secret; fails closed when `DEMO_MODE=false`):

### `POST /internal/cron/renew-watches`
Renews active Gmail Pub/Sub watches where `watch_expires_at <= NOW() + INTERVAL '48 hours'` **or** `watch_expires_at IS NULL AND oauth_token_enc IS NOT NULL`. Marks `gmail_needs_reconnect = TRUE` on permanent `invalid_grant`.
- **Response `200`:** `{ "checked": 2, "renewed": 1, "renewed_user_ids": ["..."], "failed": [] }`

### `POST /internal/cron/drain-queue`
Runs the stuck-job visibility-timeout reaper (`reclaim_stale_jobs`) first, then drains up to `max_jobs` (`1`–`100`, default `25`) pending jobs.
- **Response `200`:** `{ "reclaimed": 0, "drained": 3 }`

### `POST /internal/cron/daily-digest`
Sends one Telegram **Daily Brief** to each active, unpaused user whose local hour equals `digest_hour` (and whose `last_digest_sent_at` is null or > 20 hours ago), then marks included rows `included_in_digest = true`.
- **Query params:** optional `force=true`
- **Response `200`:** `{ "checked": 2, "sent": 1, "skipped": 1, "sent_user_ids": ["..."] }`

### `POST /api/router/reset` *(Admin Only)*
Resets all LLM provider circuit breakers back to `CLOSED`. Rejects regular user session cookies (`403`).
- **Response `200`:** `{ "ok": true, "providers": [...] }`
