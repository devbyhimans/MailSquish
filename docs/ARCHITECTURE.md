# MailSquish — System Design & Architecture

MailSquish is a push-driven, queue-worker AI Gmail triage platform designed with **1M-user distributed systems patterns** that operates at **$0/month** on free tiers for personal and small-team deployments (up to 100 Google OAuth users in unverified Production mode).

---

## 1. System Goals & Non-Functional Requirements

| Dimension | Target / Guarantee |
| --- | --- |
| **Latency** | Webhook acknowledges Pub/Sub in `< 300ms` (decoupled from LLM inference); Stage 1 deterministic rules resolve in `< 5ms` with zero LLM calls. |
| **Zero-Deletion Invariant** | Hard rule: `messages.delete` is **never** called anywhere in the codebase. Only `messages.modify` (label `MailSquish/Cleaned` and optional `INBOX` removal when Safe Mode is off). |
| **Idempotency & Durability** | Duplicate Pub/Sub deliveries coalesce via Redis sync lock + Postgres `UNIQUE (user_id, gmail_message_id)`. Jobs survive restarts and never double-process across concurrent workers. |
| **Multi-Tenant Isolation** | Every user API route enforces signed `HttpOnly` session authentication (`Depends(get_current_user)`) and scopes all SQL reads/writes by `user_id`. |
| **Cost Efficiency** | Runs at **$0/mo** across Vercel, Render Free (embedded worker), Neon Postgres, Upstash Redis, GitHub Actions crons, and free-tier LLM APIs (Groq, Gemini, Cloudflare Workers AI). |
| **Resilience** | Redis-backed circuit breakers fail over automatically across 3 LLM providers; transient failures reschedule with exponential backoff + jitter before Dead-Letter Queue (`dlq`) routing. |

---

## 2. End-to-End Email Ingestion & Triage Sequence

```mermaid
sequenceDiagram
    participant G as Gmail API
    participant PS as Google Cloud Pub/Sub
    participant API as FastAPI Webhook
    participant R as Upstash Redis
    participant PG as Neon Postgres
    participant W as Async Triage Worker
    participant LLM as LLM Failover Router
    participant TG as Telegram Bot

    G->>PS: Push mailbox change event
    PS->>API: POST /webhooks/gmail with OIDC JWT
    API->>API: Verify Bearer JWT via Google tokeninfo
    API->>R: SET lock:sync:user_id NX EX 15
    alt Lock already held
        R-->>API: nil (burst coalesced)
        API-->>PS: 200 OK status coalesced
    else Lock acquired
        API->>G: history.list from users.last_history_id
        opt HTTP 404 stale history cursor
            API->>G: messages.list newer_than:1d maxResults 25
            API->>G: profile to fetch fresh historyId
        end
        API->>PG: INSERT email_jobs ON CONFLICT DO NOTHING + update cursor
        API->>R: DEL lock:sync:user_id
        API-->>PS: 200 OK immediate ACK
    end

    loop Durable Queue Polling
        W->>PG: Claim job via FOR UPDATE SKIP LOCKED
        W->>G: messages.get format full (auto-refresh OAuth if expired)
        W->>W: Strip quoted threads, HTML, and hidden CSS
        W->>R: Check cached 4-tier sender rules
        alt Resolved in Stage 1 (rules, work Cc/auto, bulk headers)
            W->>W: Classify with 0 LLM calls
        else Requires Stage 2
            W->>LLM: Classify inside untrusted_email XML block
            LLM-->>W: Validated Pydantic JSON decision
        end
        W->>G: messages.modify label MailSquish/Cleaned (if applicable)
        W->>PG: Save processed_emails & mark job done
        opt Bucket is urgent and not paused
            alt Quiet Hours active and not Super Important
                W->>PG: Set deferred_alert = true for Daily Brief
            else Send immediately
                W->>TG: Send Important Email alert with feedback buttons
            end
        end
    end
```

---

## 3. Triage Decision Waterfall

Every incoming message passes through `backend/app/pipeline.py` in this exact deterministic order:

```mermaid
flowchart TD
    START["Incoming EmailPayload"] --> PAUSE{"User inactive or paused_until in future?"}
    PAUSE -->|"Yes"| UNTOUCHED["Leave in Inbox untouched, 0 alerts"]
    PAUSE -->|"No"| RULES{"Match 4-tier sender_rules (exact email then domain)?"}

    RULES -->|"super_important"| S1_VIP["Urgent, Keep in Inbox, Instant Alert (bypasses Quiet Hours)"]
    RULES -->|"keep_inbox"| KW_CHECK{"Matches keyword_boosters?"}
    KW_CHECK -->|"Yes"| FORCE_LLM["Boost to Urgent + Stage 2 LLM summary"]
    KW_CHECK -->|"No"| S1_KEEP["Interesting, Keep in Inbox, No buzz"]
    RULES -->|"daily_summary"| S1_DAILY["Interesting, Save for Daily Brief, Clean per Safe Mode"]
    RULES -->|"always_skip"| S1_SKIP["Useless, 0 LLM cost, Clean per Safe Mode"]

    RULES -->|"No rule match"| WORK{"Sender matches any user.work_domain?"}
    WORK -->|"Automated prefix or Cc-only"| S1_WORK["Interesting, Stage 1 update, No buzz"]
    WORK -->|"Direct To colleague"| FORCE_LLM
    WORK -->|"No"| KW2{"Matches keyword_boosters?"}
    KW2 -->|"Yes"| FORCE_LLM
    KW2 -->|"No"| BULK{"List-Unsubscribe, Precedence bulk, or Auto-Submitted?"}
    BULK -->|"Yes"| S1_BULK["Useless, 0 LLM cost, Clean per Safe Mode"]
    BULK -->|"No"| STAGE2["Stage 2: Category-Guided LLM Router"]

    FORCE_LLM --> STAGE2
    STAGE2 --> VALID{"Valid JSON and not forced urgent?"}
    VALID -->|"Forced urgent"| OUT_URGENT["Urgent, Keep in Inbox, Alert (respects Quiet Hours)"]
    VALID -->|"Invalid JSON"| OUT_UNCERTAIN["Uncertain, Keep untouched in Inbox"]
    VALID -->|"Valid"| CAT{"Check user.category_prefs for category"}
    CAT -->|"auto_skip and not urgent"| OUT_CLEAN["Useless, Clean per Safe Mode"]
    CAT -->|"daily_summary and not urgent"| OUT_DIGEST["Interesting, Clean per Safe Mode, Queue for Daily Brief"]
    CAT -->|"instant or urgent"| CONF{"Useless bucket?"}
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

---

## 4. Multi-Provider LLM Circuit Breaker & DLQ

The router in `backend/app/llm_router.py` tries configured providers in priority order: **Groq** (`GROQ_MODEL`) → **Google Gemini** (`GEMINI_MODEL`) → **Cloudflare Workers AI** (`CF_MODEL`). Circuit state is persisted per provider in Redis (`cb:{provider}:state`, `cb:{provider}:failures`, `cb:{provider}:open_until`).

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> CLOSED : HTTP 200 success (reset failures to 0)
    CLOSED --> OPEN : HTTP 429 rate limit (honor Retry-After or 60s)
    CLOSED --> OPEN : 3 consecutive 5xx or timeout failures
    OPEN --> HALF_OPEN : open_until timer expires
    HALF_OPEN --> CLOSED : Probe request succeeds
    HALF_OPEN --> OPEN : Probe request fails (reset open timer)
```

- **Failover Path:** When a provider is `OPEN`, the router immediately skips it and calls the next configured provider in the chain.
- **All-Providers-Down Backoff:** If every provider fails or is `OPEN`, `AllProvidersUnavailableError` returns the job to `email_jobs.status = 'pending'` with exponential backoff plus up to 20% random jitter: `delay = (2 ^ attempt) * 30s + jitter`.
- **Dead-Letter Queue (`dlq`):** After `max_attempts` (default `5`), or immediately upon a permanent Google OAuth `invalid_grant` revocation error, the job transitions to `status = 'dlq'` with `last_error` recorded for inspection.

---

## 5. OAuth 2.0 & Multi-Tenant Cookie Auth Flow

MailSquish uses **first-party reverse-proxy rewrites** on Vercel (`frontend/next.config.ts`) so the browser talks to one origin while FastAPI manages all authentication and session state.

```mermaid
sequenceDiagram
    participant B as Browser
    participant V as Vercel Next.js Proxy
    participant API as FastAPI Backend
    participant G as Google OAuth 2.0
    participant PG as Neon Postgres

    B->>V: GET /auth/google
    V->>API: Proxy to BACKEND_INTERNAL_URL/auth/google
    API->>API: Generate random CSRF state token
    API-->>B: 302 Google Consent + Set-Cookie oauth_state (HttpOnly, 10m)
    B->>G: Approve scopes openid email profile gmail.modify
    G-->>B: 302 /auth/google/callback?code=...&state=...
    B->>V: GET /auth/google/callback (sends oauth_state cookie)
    V->>API: Proxy callback request
    API->>API: Constant-time compare state vs oauth_state cookie
    API->>G: Exchange code for access_token & refresh_token
    API->>G: Fetch userinfo profile (email, name)
    API->>API: Encrypt token bundle with AES-256-GCM
    API->>PG: Upsert users row with oauth_token_enc BYTEA
    API->>G: Best-effort ensure MailSquish/Cleaned label & register users.watch
    API-->>B: 302 / + clear oauth_state + Set-Cookie mailsquish_session (HS256, HttpOnly, 7d)

    B->>V: GET /api/v1/overview (credentials include)
    V->>API: Proxy to /api/overview with session cookie
    API->>API: Depends(get_current_user) verifies HS256 JWT
    API->>PG: SELECT ... WHERE user_id = $1
    PG-->>API: Tenant-scoped rows
    API-->>B: 200 OK JSON
```

---

## 6. Database Schema & Indexing

Migrations in `backend/migrations/` (`001_init.sql`, `002_product_v2.sql`) run automatically in sorted order via `DATABASE_URL_UNPOOLED` (direct connection). Pooled runtime queries detect Neon `-pooler` hosts and automatically set `statement_cache_size=0` for PgBouncer transaction-mode compatibility.

```mermaid
erDiagram
    users ||--o{ sender_rules : "defines"
    users ||--o{ email_jobs : "queues"
    users ||--o{ processed_emails : "owns"
    email_jobs ||--o| processed_emails : "produces"

    users {
        uuid id PK
        text auth_user_id UK "legacy nullable"
        text email UK
        text display_name
        bytea oauth_token_enc "AES-256-GCM bundle"
        text last_history_id
        timestamptz watch_expires_at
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
        timestamptz created_at
    }
```

### Critical Indexes & Constraints
- **`email_jobs UNIQUE (user_id, gmail_message_id)`** — Transactional idempotency barrier against concurrent Pub/Sub bursts.
- **`idx_email_jobs_pending` (partial index):** `(next_run_at ASC, created_at ASC) WHERE status = 'pending'` — Keeps `FOR UPDATE SKIP LOCKED` polling fast even as completed jobs grow.
- **`idx_processed_emails_digest_pending` (partial index):** `(user_id, created_at DESC) WHERE included_in_digest = FALSE` — Fast hourly Daily Brief rollups.
- **`sender_rules UNIQUE (user_id, pattern)`** — Atomic upserts from both the Priorities UI and Telegram inline buttons.

---

## 7. Key Architectural Trade-Offs

| Decision | Chosen Approach | Alternative Considered | Trade-Off Accepted |
| --- | --- | --- | --- |
| **Durable Queue** | Postgres `FOR UPDATE SKIP LOCKED` | Kafka / RabbitMQ / SQS | Slight polling overhead (`250ms` default) in exchange for zero extra infrastructure cost and ACID enqueue-plus-cursor updates. |
| **Inbox Sync** | Gmail Pub/Sub push + `history.list` | Periodic polling | Requires GCP Pub/Sub topic, IAM publisher grant, and daily watch renewal cron; avoids wasteful quota burns and gives near-instant delivery. |
| **Auth Cookie Transport** | Vercel reverse-proxy rewrites + `SameSite=Lax` `HttpOnly` cookie | Cross-origin `SameSite=None` or `localStorage` JWT | Adds one rewrite hop on Vercel in exchange for CSRF-safe, XSS-immune first-party cookies that work reliably in Safari/iOS. |
| **Classification Pipeline** | Two-stage deterministic + 3-provider LLM router | LLM on every email | Slightly more routing logic in `pipeline.py`; drastically lowers token usage, latency, and rate-limit failures. |
| **OAuth Verification** | External **In Production** (unverified, <100 lifetime users) | Paid CASA Tier 2/3 security audit | Users see a one-time Google unverified warning (*Advanced → Go to MailSquish*); avoids annual audit costs while preventing the 7-day Testing token expiry. |
| **Worker Hosting ($0)** | Optional `RUN_EMBEDDED_WORKER=true` inside Render Free API | Separate paid Render background worker | Shares single-instance CPU/RAM and sleeps when idle; completely free and recovers queued jobs immediately on wake. |

---

## 8. Failure Modes & Recovery Matrix

| Failure Mode | System Behavior | Recovery Mechanism |
| --- | --- | --- |
| **Duplicate Pub/Sub burst** | Redis `lock:sync:{user_id}` coalesces concurrent webhooks; Postgres `UNIQUE (user_id, gmail_message_id)` drops duplicates. | Automatic (`200 OK` returned safely). |
| **Stale `historyId` (`HTTP 404`)** | `history.list` fails with `404` on expired cursors. | Falls back to `messages.list(q="newer_than:1d", maxResults=25)` and resets cursor via `profile`. |
| **Groq `429` rate limit** | Router trips `cb:groq:state = OPEN` for `Retry-After` (or `60s`). | Immediate failover to Gemini; falls over to Cloudflare if Gemini is also `OPEN`. |
| **All 3 LLM providers down** | Raises `AllProvidersUnavailableError`. | Job returns to `pending` with backoff `(2^attempts)*30s + jitter`; moves to `dlq` after 5 attempts. |
| **Malformed LLM JSON** | `parse_triage_json()` catches JSON/Pydantic validation errors. | Safe fallback (`bucket="interesting"`, `confidence=0.40` → stored as `uncertain`, untouched in Inbox). |
| **Prompt injection in email** | Hidden CSS, scripts, HTML comments, and quoted replies are stripped; payload is isolated in `<untrusted_email>` with zero tool access. | Cannot invoke Gmail APIs or mutate rules. |
| **Revoked OAuth token (`invalid_grant`)** | `get_valid_access_token()` detects permanent revocation. | Job moves straight to `dlq` (no infinite retry loop); user reconnects via Google OAuth. |
| **7-day Gmail watch expiry** | Watches expire silently if not renewed. | Daily GitHub Action (`.github/workflows/renew-watches.yml`, `03:17 UTC`) wakes Render and renews watches expiring within 48h. |
| **Render Free cold start during cron** | First request may timeout or return non-`200`. | Both GitHub Actions workflows run a 10×10s `/health` wake-up loop before invoking the cron endpoint. |
| **Redis unavailable** | Strict failure in production (`DEMO_MODE=false`) to prevent split-brain circuit state. | In `DEMO_MODE=true`, gracefully falls back to in-process lock, cache, and circuit breaker state. |

---

## 9. Scaling Blueprint: $0/mo → 1,000,000 Users

| Scale Tier | Primary Bottlenecks | Architectural Evolution |
| --- | --- | --- |
| **< 100 Users ($0/mo)** *(current)* | Single Render Free instance sleep, 100-user unverified OAuth cap | Embedded worker (`RUN_EMBEDDED_WORKER=true`), Neon Free, Upstash Free, GitHub Actions crons, free-tier LLM router. |
| **1,000 – 10,000 Users** | Google unverified user cap, single-process worker throughput, LLM free-tier rate limits | Complete Google OAuth verification + CASA Tier 2 audit; deploy dedicated stateless worker pool (`python -m app.worker` autoscale on Cloud Run / ECS); add paid low-cost LLM tiers (batch + prompt caching) and PgBouncer connection sizing. |
| **100,000 – 1,000,000 Users** | Postgres queue lock contention, `processed_emails` table growth, per-tenant noisy-neighbor bursts | Replace Postgres polling queue with Amazon SQS / Apache Kafka partitioned by `user_id`; time-partition `processed_emails` by month with retention TTL; enforce per-tenant token buckets in Redis; move hot classification to dedicated GPU inference (e.g., vLLM) with async dead-letter replay tooling. |
