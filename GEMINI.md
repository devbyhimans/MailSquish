# MailSquish — Workspace Rules & Architecture (`GEMINI.md`)

## 1. Architecture Overview

MailSquish is a push-driven, queue-worker AI Gmail triage system paired with a joyful, tactile "Jelly & Jiggle" Next.js dashboard. It uses 1M-user distributed systems patterns designed to run at $0 on free tiers for <50 real users.

### Monorepo Layout
- `/backend` — **Python 3.12+** (local dev runs Python 3.14.3), **FastAPI**, `asyncio`, `asyncpg`, `httpx`, `redis.asyncio`, `cryptography` (AES-256-GCM), `beautifulsoup4`, `pydantic-settings`, `pytest`, `pytest-asyncio`, `respx`.
  - `migrations/001_init.sql` — Postgres schema: `users` (`oauth_token_enc BYTEA`), `sender_rules`, `email_jobs` (`UNIQUE(user_id, gmail_message_id)` + partial index on `status = 'pending'`), `processed_emails`.
  - `app/main.py` — FastAPI app, webhooks (`/webhooks/gmail`, `/webhooks/telegram`), cron (`/internal/cron/renew-watches`), dashboard APIs, and sandbox simulator (`/api/simulate-email`).
  - `app/worker.py` — Async worker pool claiming jobs atomically via `FOR UPDATE SKIP LOCKED`, running Stage 1 & Stage 2 pipeline, applying safe Gmail labels (`messages.modify`), and dispatching Telegram alerts.
  - `app/sanitizer.py` — HTML / hidden-CSS stripping, truncation (600 chars), `<untrusted_email>` XML delimiting.
  - `app/llm_router.py` — Unified `LLMProvider` interface for **Groq**, **Gemini**, and **Cloudflare Workers AI** with Redis-backed circuit breakers (`CLOSED` / `OPEN` / `HALF_OPEN`), exponential backoff + jitter, and DLQ routing.
  - `app/security.py` — AES-256-GCM OAuth token encryption/decryption and Google Pub/Sub OIDC Bearer JWT verification.
  - `tests/` — Offline deterministic `pytest` suite covering all 10 required scenarios using `respx`.
- `/frontend` — **Next.js (App Router, TypeScript)**, **Tailwind CSS**, **Motion (`motion/react`)**, `lucide-react`, `canvas-confetti`.
  - Dopamine Candy light-mode palette (`#FFFDF7`, coral `#FF6B8B`, mango `#FFB84D`, mint `#2EE59D`, blueberry `#6C63FF`, dark-plum `#1E1B4B`).
  - Signature components: `<JellyButton />`, `<JellyToggle />`, `<SquishBadge />`, `<BouncyCard />`.
  - 4 views: Live Triage Overview, Interactive Email Simulator, Interest Brain & Rules Studio, Filtered Digest & Setup Wizard.
  - Respects `prefers-reduced-motion`.
- `/infra` — `docker-compose.yml` (Postgres 16 + Redis 7 + API + Worker + Frontend), production `Dockerfile`s, `vercel.json`, and `DEPLOYMENT.md`.
- Root — `.env.example`, `GEMINI.md`, `VERIFICATION_REPORT.md`.

### Core Pipeline (Option 3 — Push-Driven Queue-Worker)
1. **Event-Driven Ingestion (`POST /webhooks/gmail`)**: Verify Pub/Sub OIDC JWT (bypassable only when `DEMO_MODE=true`) → Redis lock `lock:sync:{user_id}` (TTL 15s) → Gmail `history.list` (404 fallback to `messages.list(q="newer_than:1d", maxResults=25)` + cursor reset) → `INSERT ... ON CONFLICT DO NOTHING` into `email_jobs` + atomic `last_history_id` update → immediate `200 OK`.
2. **PostgreSQL Durable Queue**: `FOR UPDATE SKIP LOCKED` atomic claims with backoff (`2^attempts * 30s` + jitter) and `dlq` after 5 attempts or `invalid_grant`.
3. **Two-Stage Filtering**:
   - Stage 1 (deterministic, 0 LLM calls): Redis-cached `sender_rules` (`vip`/`mute`) + headers (`List-Unsubscribe`, `Precedence: bulk`, `Auto-Submitted`).
   - Stage 2 (prompt-injection-safe LLM): Strip HTML/style/script/hidden CSS, truncate to 600 chars, wrap in `<untrusted_email>...</untrusted_email>`, validate strict Pydantic JSON (`bucket`, `confidence`, `summary`, `reason`).
   - Safety action: For `useless` with `confidence >= 0.80`, apply `AI/Filtered` label and remove `INBOX`. If `< 0.80`, mark `uncertain` and leave untouched in `INBOX`.
4. **Circuit-Breaking LLM Router**: Provider order Groq (`GROQ_MODEL`) → Gemini (`GEMINI_MODEL`) → Cloudflare (`CF_MODEL`). Trip `OPEN` for 60s (or `Retry-After`) on `429` or 3 consecutive `5xx`/timeouts.
5. **Telegram Feedback Loop**: Alerts for `urgent` and `interesting` with inline buttons `fb:vip:{msg_id}`, `fb:mute:{msg_id}`, `fb:wrong:{msg_id}`; `POST /webhooks/telegram` upserts `sender_rules`, invalidates Redis cache, and updates `processed_emails.user_override`.
6. **Watch Renewal & Sandbox**: `POST /internal/cron/renew-watches` renews watches expiring within 48h; `POST /api/simulate-email` injects mock emails through the full real pipeline.

## 2. Negative Constraints (Hard Rules)

- **NEVER** call `messages.delete` or permanently delete any user email. Only label and archive (`messages.modify`).
- **NEVER** store plaintext Google OAuth refresh or access tokens in Postgres — always encrypt/decrypt via AES-256-GCM.
- **NEVER** hardcode API keys or LLM model names — load all secrets and model IDs from `.env` and ship a complete `.env.example`.
- **NEVER** leave placeholder `TODO` stubs in core pipeline code (ingestion, worker, router, circuit breaker, sanitizer, Telegram callback).
- **NEVER** use `framer-motion` as the package name; use `motion` (imported from `motion/react`).

## 3. Test & Verification Commands

### Backend (from `/backend`)
```powershell
pytest -v
```

### Frontend (from `/frontend`)
```powershell
npm run lint
npx tsc --noEmit
npm run build
```

### Full Stack Local Run (from `/infra` or repo root)
```powershell
docker compose up --build
```

### Smoke Test (DEMO_MODE=true)
Send 3 simulated emails (bulk newsletter, urgent interview, prompt-injection spam) to `POST /api/simulate-email`, wait for worker processing, and inspect `processed_emails` rows + Redis circuit breaker states.

## 4. Shell & Environment Notes
- OS: Windows (PowerShell 5.1 — use `;` instead of `&&` when chaining commands).
- Observed local runtimes: Python `3.14.3`, Node `v22.17.0`, npm `10.9.2`.
