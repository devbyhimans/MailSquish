# MailSquish — System Design & Architecture

MailSquish is a push-driven, queue-worker AI Gmail triage platform designed with **1M-user distributed systems patterns** that operates at **$0/month** on free tiers for personal and small-team deployments (up to 100 Google OAuth users in unverified Production mode).

---

## 1. System Goals & Non-Functional Requirements

| Dimension | Target / Guarantee |
| --- | --- |
| **Latency** | Webhook acknowledges Pub/Sub quickly (decoupled from LLM inference; local RS256 JWKS avoids remote HTTP auth round-trips). Stage 1 deterministic rules resolve in `< 5ms` with zero LLM calls. |
| **Zero-Deletion Invariant** | Hard rule: `messages.delete` is **never** called anywhere in the codebase. Only `messages.modify` (label `MailSquish/Cleaned` and optional `INBOX` removal when Safe Mode is off). |
| **Idempotency & Durability** | Duplicate Pub/Sub deliveries coalesce via token-owned Lua sync lock + `sync:dirty` follow-up flag + Postgres `UNIQUE (user_id, gmail_message_id)`. Stuck jobs auto-recover via a 5-minute visibility-timeout reaper. |
| **Multi-Tenant Isolation** | Every user API route enforces signed `HttpOnly` session authentication (`Depends(get_current_user)`), Redis sliding-window rate limits, and `WHERE user_id = $1` query scoping. |
| **Cost Efficiency** | Runs at **$0/mo** across Vercel, Render Free (embedded event-driven worker), Neon Postgres, Upstash Redis, GitHub Actions crons, and free-tier LLM APIs (Groq, Gemini, Cloudflare Workers AI). |
| **Resilience** | Redis-backed circuit breakers (with `HALF_OPEN` single-probe lock) fail over automatically across 3 LLM providers; transient failures reschedule with exponential backoff + 20% jitter before Dead-Letter Queue (`dlq`) routing. |

---

## 2. Modular Backend Map

`backend/app/main.py` (`v2.1.0`) is a slim application factory managing lifespan startup (`validate_production_secrets()`, structured JSON logging, shared pooled `httpx.AsyncClient(max_connections=50, max_keepalive_connections=20)`, and optional embedded `TriageWorker`), `X-Request-ID` middleware, and five focused routers:

| Module | Responsibility |
| --- | --- |
| `backend/app/main.py` | App factory, lifespan, pooled HTTP client, CORS allowlist, `X-Request-ID`, `/`, `/health` |
| `backend/app/deps.py` | `get_current_user`, Redis sliding-window `enforce_rate_limit`, constant-time fail-closed `verify_cron_secret` & `verify_telegram_secret`, `safe_user_response`, `notify_worker` |
| `backend/app/logging_utils.py` | `JsonLogFormatter` emitting structured JSON logs correlated by `request_id` and `job_id` |
| `backend/app/routers/auth.py` | `/auth/google`, `/auth/google/callback` (preserves `refresh_token`), `/auth/me`, `/auth/logout`, `/auth/demo-login` (`DEMO_MODE` only) |
| `backend/app/routers/webhooks.py` | `/webhooks/gmail` (local JWKS + Lua lock + `sync:dirty` loop), `/webhooks/telegram` (token-only `/start` + `chat_id` ownership callbacks) |
| `backend/app/routers/cron.py` | `/internal/cron/renew-watches`, `/internal/cron/drain-queue`, `/internal/cron/daily-digest`, and admin `/api/router/reset` (all `X-Cron-Secret`) |
| `backend/app/routers/emails.py` | `/api/overview` (SQL `FILTER` counts), `/api/processed-emails`, `/api/emails/{id}/move`, `/api/processed-emails/{id}/rescue`, `/api/preview-recent`, `/api/simulate-email` (`DEMO_MODE` only) |
| `backend/app/routers/settings.py` | `/api/settings`, `/api/pause`, `/api/settings/interests`, `/api/rules` CRUD, `/api/telegram/link-url`, `/api/router/health` |
| `backend/app/db.py` | `PostgresRedisStore` (Neon `-pooler` `statement_cache_size=0`, advisory-locked migrations, Lua locks, `GETDEL` tokens, Postgres cache fallback) + parity `InMemoryDemoStore` |
| `backend/app/worker.py` | Event-driven `TriageWorker` (`asyncio.Event` wakeup, 30s idle sleep, 60s reaper sweep, `process_job_by_id`) |
| `backend/app/pipeline.py` | Pause → 4-tier Rules → Work Domain → Keywords → ATS-safe Stage 1 → Stage 2 LLM → Safe Mode → Quiet Hours → idempotent `telegram_sent_at` |
| `backend/app/llm_router.py` | `GroqProvider` → `GeminiProvider` → `CloudflareProvider` (`@cf/google/gemma-4-26b-a4b-it`), `HALF_OPEN` single-probe lock, immediate `OPEN` on `429`/`410` |
| `backend/app/gmail_client.py` | `messages.modify` only, paginated `history.list` (up to 20 pages), `GmailRateLimitError` (`429`/`403`), `GmailInvalidGrantError` |
| `backend/app/sanitizer.py` | `MAX_RAW_HTML_BYTES = 250_000`, quoted-thread & hidden-CSS stripping, 600-char cap, `<untrusted_email>` XML delimiting |
| `backend/app/security.py` | AES-256-GCM envelope, HS256 session cookies, cached RS256 Google Pub/Sub JWKS verifier (`PyJWKClient` in `asyncio.to_thread`) |
| `backend/app/telegram.py` | Human-first alerts, Daily Brief formatter, strict `chat_id` → `user_id` callback ownership verification |
| `backend/evals/` | 60-email adversarial dataset (`dataset.json`) + `run_eval.py` (`--mode offline` / `--mode live --delay 2.1`) |

---

## 3. End-to-End Email Ingestion & Triage Sequence

```mermaid
sequenceDiagram
    participant G as Gmail API
    participant PS as Google Cloud Pub/Sub
    participant API as FastAPI Webhook
    participant R as Upstash Redis
    participant PG as Neon Postgres
    participant W as TriageWorker
    participant LLM as LLM Failover Router
    participant TG as Telegram Bot

    G->>PS: Push mailbox change event
    PS->>API: POST /webhooks/gmail with OIDC JWT
    API->>API: Verify RS256 JWT locally via cached PyJWKClient (asyncio.to_thread)
    API->>R: Acquire token-owned Lua lock lock:sync:user_id (TTL 20s)
    alt Lock already held by active sync
        API->>R: SET sync:dirty:user_id (TTL 60s)
        API-->>PS: 200 OK status coalesced
    else Lock acquired
        loop Up to 3 passes while sync:dirty is set
            API->>G: Paginated history.list (up to 20 pages)
            opt HTTP 404 stale history cursor
                API->>G: messages.list newer_than:1d maxResults 25
                API->>G: profile to fetch fresh historyId
            end
            API->>PG: INSERT email_jobs ON CONFLICT DO NOTHING + update cursor
            API->>R: GETDEL sync:dirty:user_id
        end
        API->>R: Release lock via Lua token-equality check
        API->>W: Signal asyncio.Event wakeup (notify_new_job)
        API-->>PS: 200 OK immediate ACK
    end

    loop Event-driven queue loop (30s idle sleep)
        W->>PG: Every 60s reap stale processing jobs older than 5m
        W->>PG: Claim pending job via FOR UPDATE SKIP LOCKED
        W->>G: messages.get format full (auto-refresh OAuth on 401)
        W->>W: Off-loop asyncio.to_thread sanitize (250 KB cap, quotes, hidden CSS)
        W->>R: Read cached 4-tier sender_rules (Postgres fallback on Redis error)
        alt Resolved in ATS-safe Stage 1
            W->>W: Classify with 0 LLM calls
        else Requires Stage 2
            W->>LLM: Classify inside untrusted_email XML block
            LLM-->>W: Validated Pydantic JSON decision
        end
        W->>G: messages.modify label MailSquish/Cleaned (if applicable)
        W->>PG: Save processed_emails & mark job done
        opt Bucket is urgent and telegram_sent_at is NULL
            alt Quiet Hours active and not Super Important
                W->>PG: Set deferred_alert = true for Daily Brief
            else Send immediately
                W->>TG: Send Important Email alert with feedback buttons
                W->>PG: Set telegram_sent_at = NOW() (idempotency guard)
            end
        end
    end
```

---

## 4. ATS-Safe 7-Step Triage Waterfall

Every incoming message passes through `backend/app/pipeline.py` in this exact deterministic order:

```mermaid
flowchart TD
    START["Incoming EmailPayload"] --> PAUSE{"1. User inactive or paused_until in future?"}
    PAUSE -->|"Yes"| UNTOUCHED["Leave in Inbox untouched, 0 alerts"]
    PAUSE -->|"No"| RULES{"2. Match 4-tier sender_rules (exact email then domain)?"}

    RULES -->|"super_important"| S1_VIP["Urgent, Keep in Inbox, Instant Alert (bypasses Quiet Hours)"]
    RULES -->|"keep_inbox"| KW_CHECK{"Matches keyword_boosters?"}
    KW_CHECK -->|"Yes"| FORCE_LLM["Boost to Urgent + Stage 2 LLM summary"]
    KW_CHECK -->|"No"| S1_KEEP["Interesting, Keep in Inbox, No buzz"]
    RULES -->|"daily_summary"| S1_DAILY["Interesting, Save for Daily Brief, Clean per Safe Mode"]
    RULES -->|"always_skip"| S1_SKIP["Useless, 0 LLM cost, Clean per Safe Mode"]

    RULES -->|"No rule match"| WORK{"3. Sender matches any user.work_domain?"}
    WORK -->|"Automated prefix or Cc-only"| S1_WORK["Interesting, Stage 1 update, No buzz"]
    WORK -->|"Direct To colleague"| FORCE_LLM
    WORK -->|"No"| KW2{"4. Matches keyword_boosters?"}
    KW2 -->|"Yes"| FORCE_LLM
    KW2 -->|"No"| HIGH_SIG{"5. High-signal ATS domain, subject term, or work domain?"}

    HIGH_SIG -->|"Yes (protect List-Unsubscribe)"| STAGE2["6. Stage 2: Category-Guided LLM Router"]
    HIGH_SIG -->|"No"| BULK{"Precedence bulk/list/junk or Auto-Submitted?"}
    BULK -->|"Yes"| S1_BULK["Useless, 0 LLM cost, Clean per Safe Mode"]
    BULK -->|"No (List-Unsubscribe passed as metadata)"| STAGE2

    FORCE_LLM --> STAGE2
    STAGE2 --> VALID{"Valid JSON and not forced urgent?"}
    VALID -->|"Forced urgent"| OUT_URGENT["Urgent, Keep in Inbox, Alert (respects Quiet Hours)"]
    VALID -->|"Invalid JSON"| OUT_UNCERTAIN["Uncertain, Keep untouched in Inbox"]
    VALID -->|"Valid"| CAT{"Check user.category_prefs for category"}
    CAT -->|"auto_skip and not urgent"| OUT_CLEAN["Useless, Clean per Safe Mode"]
    CAT -->|"daily_summary and not urgent"| OUT_DIGEST["Interesting, Clean per Safe Mode, Queue for Daily Brief"]
    CAT -->|"instant or urgent"| CONF{"7. Useless bucket confidence check"}
    CONF -->|"Yes and confidence >= 0.80"| OUT_CLEAN
    CONF -->|"Yes and confidence < 0.80"| OUT_UNCERTAIN
    CONF -->|"No (urgent / interesting)"| OUT_KEEP["Keep in Inbox; alert only if urgent"]

    OUT_CLEAN --> SAFEMODE{"user.safe_mode enabled?"}
    S1_SKIP --> SAFEMODE
    S1_BULK --> SAFEMODE
    S1_DAILY --> SAFEMODE
    OUT_DIGEST --> SAFEMODE
    SAFEMODE -->|"True (default)"| LBL_ONLY["Apply MailSquish/Cleaned label only (stay in Inbox)"]
    SAFEMODE -->|"False (Auto-Clean)"| ARCHIVE["Apply MailSquish/Cleaned label and remove INBOX"]
```

> **ATS Protection Detail:** `HIGH_SIGNAL_SENDER_DOMAINS` (`greenhouse.io`, `lever.co`, `ashbyhq.com`, `workday.com`, `myworkday.com`, `smartrecruiters.com`, `icims.com`, `hackerrank.com`, `codility.com`, `github.com`, `atlassian.net`) and `HIGH_SIGNAL_SUBJECT_TERMS` (`interview`, `offer`, `assessment`, `otp`, `verification code`, `security alert`, `sign-in`, `flight`, `boarding pass`) ensure `List-Unsubscribe` alone never auto-archives critical mail in Stage 1.

---

## 5. Multi-Provider LLM Circuit Breaker & DLQ

The router in `backend/app/llm_router.py` tries configured providers in priority order: **Groq** (`GROQ_MODEL`) → **Google Gemini** (`GEMINI_MODEL`) → **Cloudflare Workers AI** (`CF_MODEL`, currently `@cf/google/gemma-4-26b-a4b-it`).

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> CLOSED : HTTP 200 success (reset consecutive failures to 0)
    CLOSED --> OPEN : HTTP 429 rate limit (honor Retry-After or 60s)
    CLOSED --> OPEN : HTTP 410 model retired (trip immediately)
    CLOSED --> OPEN : 3 consecutive 5xx or timeout failures
    OPEN --> HALF_OPEN : open_until timer expires
    HALF_OPEN --> HALF_OPEN : Acquire single probe_lock (concurrent callers skip)
    HALF_OPEN --> CLOSED : Probe request succeeds (release probe_lock)
    HALF_OPEN --> OPEN : Probe request fails (reset open timer, release probe_lock)
```

- **Single-Probe `HALF_OPEN` Lock:** Prevents thundering-herd probe storms when a cooldown timer expires across concurrent worker tasks.
- **Cloudflare Dual-Schema Support:** Sends `response_format: {"type": "json_object"}` and `temperature: 0.0`, and parses both `result.response` and OpenAI-style `result.choices[0].message.content`.
- **Backoff, Reaper & DLQ:**
  - `AllProvidersUnavailableError` or `GmailRateLimitError` (`429`/`403`) returns the job to `pending` with exponential backoff + up to 20% jitter: `(2 ^ attempt) * 30s + jitter`.
  - If a worker crashes mid-flight, `reclaim_stale_jobs()` sweeps `processing` rows with `locked_at` older than `300s` back to `pending` (or `dlq` when `attempts + 1 >= max_attempts`).
  - Permanent `GmailInvalidGrantError` moves the job straight to `dlq` and sets `users.gmail_needs_reconnect = TRUE` so the UI surfaces a calm **Reconnect Gmail** banner.

---

## 6. OAuth 2.0 & Multi-Tenant Cookie Auth Flow

MailSquish uses **first-party reverse-proxy rewrites** on Vercel (`frontend/next.config.ts`) so the browser talks to one origin while FastAPI manages authentication, token encryption, and tenant isolation.

```mermaid
sequenceDiagram
    participant B as Browser
    participant V as Vercel Next.js Proxy
    participant API as FastAPI Auth Router
    participant G as Google OAuth 2.0
    participant PG as Neon Postgres

    B->>V: GET /auth/google
    V->>API: Proxy to BACKEND_INTERNAL_URL/auth/google
    API->>API: IP rate limit (20/min) + generate random CSRF state
    API-->>B: 302 Google Consent + Set-Cookie oauth_state (HttpOnly, 10m)
    B->>G: Approve openid email profile gmail.modify
    G-->>B: 302 /auth/google/callback?code=...&state=...
    B->>V: GET /auth/google/callback (sends oauth_state cookie)
    V->>API: Proxy callback request
    API->>API: hmac.compare_digest(state, oauth_state)
    API->>G: Exchange code for access_token and refresh_token
    API->>G: Fetch userinfo profile (email, name)
    API->>PG: Check existing user row
    opt Google omitted refresh_token on re-login
        API->>API: Decrypt existing oauth_token_enc and carry over refresh_token
    end
    API->>API: Encrypt token bundle with AES-256-GCM
    API->>PG: Upsert users row & clear gmail_needs_reconnect = FALSE
    API->>G: Best-effort ensure MailSquish/Cleaned label & register users.watch
    API-->>B: 302 / + clear oauth_state + Set-Cookie mailsquish_session (HS256, HttpOnly, 7d)

    B->>V: GET /api/v1/overview (credentials include)
    V->>API: Proxy to /api/overview with session cookie
    API->>API: Depends(get_current_user) verifies HS256 JWT + 60/min user rate limit
    API->>PG: SQL COUNT(*) FILTER ... WHERE user_id = $1
    PG-->>API: Tenant-scoped rows
    API-->>B: 200 OK JSON + X-Request-ID
```

---

## 7. Database Schema & Indexing

Migrations in `backend/migrations/` (`001_init.sql`, `002_product_v2.sql`, `003_hardening.sql`) run automatically in sorted order via `DATABASE_URL_UNPOOLED` inside a Postgres session advisory lock (`pg_advisory_lock(74839201)`), skipping filenames already recorded in `schema_migrations`. Pooled runtime queries detect Neon `-pooler` hosts and automatically set `statement_cache_size=0` for PgBouncer transaction-mode compatibility.

```mermaid
erDiagram
    users ||--o{ sender_rules : "defines"
    users ||--o{ email_jobs : "queues"
    users ||--o{ processed_emails : "owns"
    email_jobs ||--o| processed_emails : "produces"

    schema_migrations {
        text filename PK
        timestamptz applied_at
    }

    users {
        uuid id PK
        text auth_user_id UK "legacy nullable"
        text email UK
        text display_name
        bytea oauth_token_enc "AES-256-GCM bundle"
        text last_history_id
        timestamptz watch_expires_at
        boolean gmail_needs_reconnect "default false"
        text interests_prompt
        text telegram_chat_id
        boolean is_active
        boolean safe_mode "default true"
        timestamptz paused_until
        text work_domain "comma-separated up to 15"
        jsonb category_prefs
        text_array keyword_boosters
        boolean digest_enabled "default true"
        smallint digest_hour "0-23 local"
        text user_timezone "IANA timezone"
        boolean quiet_hours_enabled "default false"
        smallint quiet_start_hour "default 23"
        smallint quiet_end_hour "default 8"
        timestamptz last_digest_sent_at
        timestamptz created_at
        timestamptz updated_at
    }

    sender_rules {
        uuid id PK
        uuid user_id FK
        text pattern "email or domain"
        text pattern_type "email | domain"
        text action "super_important | keep_inbox | daily_summary | always_skip"
        text label "optional friendly note"
        timestamptz created_at
    }

    email_jobs {
        uuid id PK
        uuid user_id FK
        text gmail_message_id
        text history_id
        jsonb payload_json "optional sandbox payload"
        text status "pending | processing | done | dlq"
        int attempts
        int max_attempts "default 5"
        timestamptz next_run_at
        timestamptz locked_at
        text last_error
        timestamptz created_at
        timestamptz updated_at
    }

    processed_emails {
        uuid id PK
        uuid user_id FK
        uuid job_id FK "nullable"
        text gmail_message_id
        text sender
        text subject
        text snippet
        text stage_resolved "stage1 | stage2"
        text bucket "urgent | interesting | useless | uncertain"
        float confidence "0.0-1.0"
        text summary
        jsonb summary_bullets "1-2 concise bullets"
        text action_needed "nullable max 28 chars"
        text reason
        text llm_provider "nullable"
        int latency_ms
        text gmail_action
        text user_override
        boolean included_in_digest "default false"
        boolean deferred_alert "default false"
        timestamptz telegram_sent_at "idempotency guard"
        timestamptz created_at
    }
```

### Critical Indexes & Constraints
- **`email_jobs UNIQUE (user_id, gmail_message_id)`** — Transactional idempotency barrier against duplicate Pub/Sub bursts.
- **`idx_email_jobs_pending` (partial index):** `(next_run_at ASC, created_at ASC) WHERE status = 'pending'` — Keeps `FOR UPDATE SKIP LOCKED` claims fast as history grows.
- **`idx_email_jobs_processing_locked` (partial index):** `(locked_at ASC) WHERE status = 'processing'` — Keeps 60s visibility-timeout reaper scans `O(in-flight)`.
- **`idx_email_jobs_user_status_created`:** `(user_id, status, created_at DESC)` — Fast tenant-scoped job lookups and overview counts.
- **`idx_processed_emails_digest_pending` (partial index):** `(user_id, created_at DESC) WHERE included_in_digest = FALSE` — Fast hourly Daily Brief rollups.
- **`sender_rules UNIQUE (user_id, pattern)`** — Atomic upserts from both the Priorities UI and Telegram inline buttons.

---

## 8. Key Architectural Trade-Offs

| Decision | Chosen Approach | Alternative Considered | Trade-Off Accepted |
| --- | --- | --- | --- |
| **Durable Queue** | Postgres `FOR UPDATE SKIP LOCKED` + event wakeup + 5m reaper | Kafka / RabbitMQ / SQS | Slight idle poll fallback (`30s`) in exchange for zero extra infra cost and ACID enqueue-plus-cursor updates. |
| **Pub/Sub Auth** | Cached local RS256 JWKS (`PyJWKClient` in `asyncio.to_thread`) | Remote HTTP verification per push | 1-hour key cache refresh in exchange for zero per-webhook auth network latency and outage coupling. |
| **Auth Cookie Transport** | Vercel reverse-proxy rewrites + `SameSite=Lax` `HttpOnly` cookie | Cross-origin `SameSite=None` or `localStorage` JWT | Adds one rewrite hop on Vercel for CSRF-safe, XSS-immune first-party cookies that work cleanly in Safari/iOS. |
| **Classification Pipeline** | ATS-safe Stage 1 + 3-provider LLM router | LLM on every email | Slightly more routing logic in `pipeline.py`; cuts token cost, latency, and false positives on recruiting/security mail. |
| **OAuth Verification** | External **In Production** (unverified, `<100` lifetime users) | Paid CASA Tier 2/3 security audit | Users see a one-time Google notice (*Advanced → Go to MailSquish*); avoids annual audit costs and prevents 7-day Testing token expiry. |
| **Worker Hosting ($0)** | `RUN_EMBEDDED_WORKER=true` inside Render Free API | Separate paid Render background worker | Shares single-instance CPU/RAM and sleeps after 15m idle; completely free and drains queued jobs immediately on wake. |

---

## 9. Failure Modes & Recovery Matrix

| Failure Mode | System Behavior | Recovery Mechanism |
| --- | --- | --- |
| **Concurrent Pub/Sub burst** | Lua token-owned `lock:sync:{user_id}` prevents race releases; secondary pushes set `sync:dirty:{user_id}`. | Lock holder loops up to 3 `history.list` passes via `GETDEL sync:dirty`, ensuring zero burst drops. |
| **Stale `historyId` (`HTTP 404`)** | `history.list` fails with `404` on expired cursors. | Falls back to `messages.list(q="newer_than:1d", maxResults=25)` and resets cursor via `profile`. |
| **Multi-page Gmail history** | Large sync backlog spans multiple pages. | `fetch_incremental_message_ids()` follows `nextPageToken` up to `20` pages. |
| **Gmail `429` / `403 rateLimitExceeded`** | `GmailRateLimitError` captures `Retry-After`. | Worker reschedules job with backoff instead of marking failed. |
| **Worker crash mid-job** | Row stays `status = 'processing'` with stale `locked_at`. | `reclaim_stale_jobs()` sweeps every `60s` and re-queues rows older than `300s` (or routes to `dlq` at `max_attempts`). |
| **Groq `429` or retired model `410`** | Router trips circuit `OPEN` immediately (`Retry-After` or `60s`). | Immediate failover to Gemini, then Cloudflare (`@cf/google/gemma-4-26b-a4b-it`). |
| **All 3 LLM providers down** | Raises `AllProvidersUnavailableError`. | Job returns to `pending` with `(2^attempts)*30s + jitter`; routes to `dlq` after 5 attempts. |
| **Duplicate Telegram alert on retry** | Worker retries after partial failure post-send. | `processed_emails.telegram_sent_at` prevents sending duplicate alerts for the same message. |
| **Redis temporary blip on rules lookup** | `get_cached_sender_rules()` / `invalidate_rules_cache()` catch Redis errors. | Falls back cleanly to live Postgres query without failing email triage. |
| **Missing initial `watch_expires_at`** | OAuth callback watch registration fails transiently. | `get_expiring_watches()` includes `watch_expires_at IS NULL AND oauth_token_enc IS NOT NULL`, so daily cron self-heals it. |
| **Revoked OAuth token (`invalid_grant`)** | Permanent revocation detected during sync, move, or watch renewal. | Job moves straight to `dlq`, `users.gmail_needs_reconnect` becomes `TRUE`, UI shows **Reconnect Gmail** banner. |
| **Render Free 15m idle sleep** | First cron request may wake a sleeping container. | Both GitHub Actions crons retry `/health` 10×10s with `--max-time 90 --retry 2` before firing cron endpoints. |
| **Rolling deploy DDL race** | Two replicas run migrations simultaneously. | `pg_advisory_lock(74839201)` + `schema_migrations` table serialize and skip applied migrations. |

---

## 10. Scaling Blueprint: $0/mo → 1,000,000 Users

| Scale Tier | Primary Bottlenecks | Architectural Evolution |
| --- | --- | --- |
| **< 100 Users ($0/mo)** *(current)* | Render Free 15m idle sleep, 100-user unverified OAuth cap | Embedded worker (`RUN_EMBEDDED_WORKER=true`), Neon Free, Upstash Free, GitHub Actions crons, free-tier LLM router. |
| **1,000 – 10,000 Users** | Google unverified user cap, single-process worker throughput, LLM free-tier RPM caps | Complete Google OAuth verification + CASA Tier 2 audit; deploy stateless autoscaled worker pool (`python -m app.worker`); add paid low-cost LLM tiers (batch + prompt caching) and tune PgBouncer pool sizing. |
| **100,000 – 1,000,000 Users** | Postgres queue lock contention, `processed_emails` growth, noisy-neighbor bursts | Replace Postgres polling queue with Amazon SQS / Apache Kafka partitioned by `user_id`; time-partition `processed_emails` by month with retention TTL; tighten distributed Redis token buckets; move hot classification to dedicated GPU inference (e.g., vLLM) with DLQ replay tooling. |
