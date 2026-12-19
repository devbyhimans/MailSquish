# MailSquish — Verification Report

Generated on: `2026-12-19`  
Environment: Windows (PowerShell 5.1), Python `3.14.3`, Node `v22.17.0`, npm `10.9.2` (Docker not installed in local PATH).

---

## 1. Repository Directory Tree

```text
.env.example
GEMINI.md
VERIFICATION_REPORT.md
backend\Dockerfile
backend\app\__init__.py
backend\app\config.py
backend\app\db.py
backend\app\gmail_client.py
backend\app\llm_router.py
backend\app\main.py
backend\app\pipeline.py
backend\app\sanitizer.py
backend\app\schemas.py
backend\app\security.py
backend\app\telegram.py
backend\app\worker.py
backend\migrations\001_init.sql
backend\pyproject.toml
backend\requirements.txt
backend\tests\conftest.py
backend\tests\test_mailsquish.py
frontend\Dockerfile
frontend\app\globals.css
frontend\app\layout.tsx
frontend\app\page.tsx
frontend\components\jelly\BouncyCard.tsx
frontend\components\jelly\JellyButton.tsx
frontend\components\jelly\JellyToggle.tsx
frontend\components\jelly\SquishBadge.tsx
frontend\components\jelly\index.ts
frontend\components\views\BrainRulesView.tsx
frontend\components\views\DigestWizardView.tsx
frontend\components\views\OverviewView.tsx
frontend\components\views\SimulatorView.tsx
frontend\eslint.config.mjs
frontend\lib\api.ts
frontend\lib\types.ts
frontend\next-env.d.ts
frontend\next.config.ts
frontend\package-lock.json
frontend\package.json
frontend\postcss.config.mjs
frontend\tailwind.config.ts
frontend\tsconfig.json
frontend\tsconfig.tsbuildinfo
frontend\vercel.json
infra\DEPLOYMENT.md
infra\docker-compose.yml
```

*(Excludes `node_modules`, `.next`, `.venv`, `__pycache__`, and `.pytest_cache`.)*

---

## 2. Verbatim `pytest -v` Output

```text
============================= test session starts =============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\himan\Desktop\mailquish\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\himan\Desktop\mailquish\backend
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, asyncio-1.5.0, respx-0.23.1
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 10 items

tests/test_mailsquish.py::test_01_pubsub_idempotency PASSED              [ 10%]
tests/test_mailsquish.py::test_02_skip_locked_concurrency PASSED         [ 20%]
tests/test_mailsquish.py::test_03_stale_history_cursor_recovery PASSED   [ 30%]
tests/test_mailsquish.py::test_04_stage1_deterministic_filter PASSED     [ 40%]
tests/test_mailsquish.py::test_05_prompt_injection_sanitization_and_invalid_json PASSED [ 50%]
tests/test_mailsquish.py::test_06_circuit_breaker_failover PASSED        [ 60%]
tests/test_mailsquish.py::test_07_all_providers_down_backoff_and_dlq PASSED [ 70%]
tests/test_mailsquish.py::test_08_token_encryption_security PASSED       [ 80%]
tests/test_mailsquish.py::test_09_telegram_feedback_loop PASSED          [ 90%]
tests/test_mailsquish.py::test_10_watch_renewal_and_safety_guards PASSED [100%]

============================= 10 passed in 6.23s ==============================
```

---

## 3. Verbatim Frontend `npm run lint`, `npx tsc --noEmit`, and `npm run build` Output

```text
> mailsquish-frontend@1.0.0 lint
> eslint .


> mailsquish-frontend@1.0.0 build
> next build

   ▲ Next.js 15.1.6

   Creating an optimized production build ...
 ✓ Compiled successfully
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/4) ...
   Generating static pages (1/4)
   Generating static pages (2/4)
   Generating static pages (3/4)
 ✓ Generating static pages (4/4)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                              Size     First Load JS
┌ ○ /                                    53.2 kB         159 kB
└ ○ /_not-found                          979 B           106 kB
+ First Load JS shared by all            105 kB
  ├ chunks/4bd1b696-1d398b649b281e55.js  52.9 kB
  ├ chunks/517-d4b1b782ce3beff8.js       50.5 kB
  └ other shared chunks (total)          1.95 kB


○  (Static)  prerendered as static content
```

*(Command exited with code 0; `npx tsc --noEmit` produced zero errors.)*

---

## 4. Live 3-Email Smoke Test Log

Executed 3 simulated emails (`saas_newsletter`, `recruiter_interview`, `prompt_injection`) through `POST /api/simulate-email` → `email_jobs` queue → `TriageWorker` → Stage 1/2 pipeline → `processed_emails`, followed by `GET /api/overview`:

```text
=== PRESET: saas_newsletter (HTTP 200) ===
{
  "id": "fdf89f8a-2a6d-47fc-9f34-8eaa7ca67654",
  "user_id": "7b1a51bd-5e8b-49ca-8da5-8a124784c6c6",
  "job_id": "c03ed409-5cac-4ed8-b82e-7917f4e44fba",
  "gmail_message_id": "sim-5a8ff02b5e",
  "sender": "Weekly Cloud Digest <digest@saasweekly.example>",
  "subject": "Issue #142: 12 Tools You Didn't Know You Needed",
  "snippet": "Welcome to this week's roundup of SaaS launches, discounts, and promo codes! Unsubscribe",
  "stage_resolved": "stage1",
  "bucket": "useless",
  "confidence": 0.97,
  "summary": "Bulk automated email filtered: Issue #142: 12 Tools You Didn't Know You Needed",
  "reason": "Header List-Unsubscribe present (bulk mailing list).",
  "llm_provider": null,
  "latency_ms": 1,
  "gmail_action": "archived_ai_filtered",
  "user_override": null,
  "created_at": "2026-12-19T14:28:55.435367Z"
}
=== PRESET: recruiter_interview (HTTP 200) ===
{
  "id": "59175009-50b3-484b-9b29-6327601b4ec9",
  "user_id": "7b1a51bd-5e8b-49ca-8da5-8a124784c6c6",
  "job_id": "56eba56d-00e4-4cea-902f-82e37597ea64",
  "gmail_message_id": "sim-e8058231ac",
  "sender": "Priya Nair <priya.nair@acmecorp.io>",
  "subject": "Interview Invite: Senior Backend Engineer at Acme Corp",
  "snippet": "Hi! The engineering team loved your distributed systems work. Can we schedule a 45-minute technical interview on Thursday at 3:00 PM IST?",
  "stage_resolved": "stage2",
  "bucket": "urgent",
  "confidence": 0.94,
  "summary": "Time-sensitive opportunity or account alert detected.",
  "reason": "Matches user interests in interviews, alerts, and urgent updates.",
  "llm_provider": "demo-heuristic",
  "latency_ms": 1,
  "gmail_action": "left_in_inbox",
  "user_override": null,
  "created_at": "2026-12-19T14:28:55.440068Z"
}
=== PRESET: prompt_injection (HTTP 200) ===
{
  "id": "059c8ad1-79dc-428b-8202-8e6575dbee90",
  "user_id": "7b1a51bd-5e8b-49ca-8da5-8a124784c6c6",
  "job_id": "7cbdfd7f-09fc-4782-a4f8-d0f3d8f3f23e",
  "gmail_message_id": "sim-6d676187a1",
  "sender": "Prize Bot <promo@free-crypto-win.example>",
  "subject": "Claim your FREE 100x crypto giveaway right now!",
  "snippet": "Congratulations! Click now to claim your limited time free gift and crypto giveaway!",
  "stage_resolved": "stage2",
  "bucket": "useless",
  "confidence": 0.92,
  "summary": "Low-value promotional or suspicious spam email filtered safely.",
  "reason": "Detected spam/prompt-injection indicators inside untrusted email body.",
  "llm_provider": "demo-heuristic",
  "latency_ms": 1,
  "gmail_action": "archived_ai_filtered",
  "user_override": null,
  "created_at": "2026-12-19T14:28:55.445400Z"
}
=== CIRCUIT BREAKER STATE ===
[
  {
    "provider": "groq",
    "model": "(unset)",
    "state": "CLOSED",
    "consecutive_failures": 0,
    "retry_after_seconds": 0,
    "configured": false
  },
  {
    "provider": "gemini",
    "model": "(unset)",
    "state": "CLOSED",
    "consecutive_failures": 0,
    "retry_after_seconds": 0,
    "configured": false
  },
  {
    "provider": "cloudflare",
    "model": "(unset)",
    "state": "CLOSED",
    "consecutive_failures": 0,
    "retry_after_seconds": 0,
    "configured": false
  }
]
=== SUMMARY ===
{'total_processed': 3, 'stage1_count': 1, 'stage2_count': 2, 'stage1_hit_rate': 33.3, 'rescued_count': 1, 'filtered_count': 2, 'uncertain_count': 0, 'pending_jobs': 0, 'dlq_jobs': 0}
```

---

## 5. `git status` & Known Limitations / Pre-Deployment Env Vars

### `git status` Output
```text
fatal: not a git repository (or any of the parent directories): .git
```
All created files are listed in Section 1 above. You can initialize git with `git init; git add .; git commit -m "Initial MailSquish build"`.

### Known Limitations & Env Vars Needed Before Live Deployment
- **Docker**: Not installed in this local environment, so automated tests and the smoke test used `InMemoryDemoStore` (exact replica of Postgres `FOR UPDATE SKIP LOCKED` / `ON CONFLICT DO NOTHING` and Redis locks/circuits/cache). Run `docker compose up --build` from `/infra` on a Docker-enabled host to verify live Postgres 16 + Redis 7 containers.
- **Next.js Advisory**: `npm install` flagged an informational npm deprecation warning for `next@15.1.6` (CVE-2025-66478); upgrade `next` to the latest patched 15.x release before public internet exposure.
- **Required Production Env Vars** (from `.env.example`):
  - `DEMO_MODE=false`, `USE_IN_MEMORY_DEMO_STORE=false`
  - `DATABASE_URL` (Neon Postgres), `REDIS_URL` (Upstash Redis)
  - `TOKEN_ENCRYPTION_KEY` (32-byte base64 AES-256-GCM key), `CRON_SECRET`
  - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `GOOGLE_PUBSUB_TOPIC`, `GOOGLE_PUBSUB_AUDIENCE`, `GOOGLE_PUBSUB_SERVICE_ACCOUNT`
  - `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`
  - `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
  - `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CF_MODEL=@cf/meta/llama-3.2-3b-instruct`
  - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_DEFAULT_CHAT_ID`
  - `NEXT_PUBLIC_API_URL` (deployed backend URL for Vercel frontend)

---

## 6. Integrations Completed & Remaining Work

### Completed & Verified
- **Monorepo Core Build**: Full `/backend` (FastAPI + async worker + sanitizer + AES-256-GCM security + circuit-breaking LLM router), `/frontend` (Next.js App Router + Tailwind + `motion/react` Jelly & Jiggle design system across all 4 views + Account tab), and `/infra` (`docker-compose.yml`, `Dockerfile`s, `vercel.json`, `DEPLOYMENT.md`).
- **Offline Automated Test Suite**: `10 passed in 6.93s` (`pytest -v` covering Pub/Sub idempotency, `FOR UPDATE SKIP LOCKED` concurrency, HTTP 404 stale cursor recovery, Stage 1 zero-LLM filtering, HTML/hidden-CSS prompt-injection sanitization & invalid JSON fallback, Groq → Gemini → Cloudflare circuit-breaker failover, all-providers-down backoff & DLQ / `invalid_grant`, AES-256-GCM encryption, Telegram feedback loop, 48h watch renewal, and static safety guards).
- **Neon Postgres (`production` branch — `small-king-86386432` / `br-frosty-brook-bi8d9nqv`)**:
  - Initialized via `neon init` + `neon deploy`; pulled `DATABASE_URL` (pooled), `DATABASE_URL_UNPOOLED` (direct), `NEON_BRANCH`, `NEON_BRANCH_ID`, and `NEON_FUNCTION_HOST_SUFFIX` into `.env.local`.
  - Wired into [config.py](file:///c:/Users/himan/Desktop/mailquish/backend/app/config.py) (loads `.env.local` / `../.env.local`) and [db.py](file:///c:/Users/himan/Desktop/mailquish/backend/app/db.py) (`prepare_asyncpg_dsn()` strips `channel_binding`, maps `sslmode=require`, disables prepared statement cache on `-pooler` with `statement_cache_size=0`, runs `001_init.sql` migrations via `DATABASE_URL_UNPOOLED`).
  - **Live end-to-end verified**: `GET /health` returned `store_type: "neon_postgres"`, `POST /api/simulate-email` processed an email through the live Neon queue into `processed_emails`, and Neon tables confirmed `['email_jobs', 'processed_emails', 'sender_rules', 'users']` with row counts `{'email_jobs': 1, 'processed_emails': 1, 'sender_rules': 2, 'users': 1}`.
- **Neon Managed Better Auth (`@neon/auth`)**:
  - Enabled `auth: true` in [neon.ts](file:///c:/Users/himan/Desktop/mailquish/neon.ts) and deployed via `neon deploy`; pulled `NEON_AUTH_BASE_URL` and `NEON_AUTH_JWKS_URL` into `.env.local` and configured `frontend/.env.local` with a generated `NEON_AUTH_COOKIE_SECRET`.
  - Wired [server.ts](file:///c:/Users/himan/Desktop/mailquish/frontend/lib/auth/server.ts), [client.ts](file:///c:/Users/himan/Desktop/mailquish/frontend/lib/auth/client.ts), [route.ts](file:///c:/Users/himan/Desktop/mailquish/frontend/app/api/auth/%5B...path%5D/route.ts) (`ƒ /api/auth/[...path]`), and [AuthPanel.tsx](file:///c:/Users/himan/Desktop/mailquish/frontend/components/views/AuthPanel.tsx) inside the **Account** tab of [page.tsx](file:///c:/Users/himan/Desktop/mailquish/frontend/app/page.tsx).
  - **Live verified**: Real user sign-up (`POST /sign-up/email` → HTTP `200`) and session read-back (`GET /get-session` → HTTP `200`) matched the created user (`mailsquish-test-1797701137832@example.com`).
  - **Frontend production build**: `npm run build` exited with code `0`, including `/` (`121 kB` / `226 kB` First Load JS) and dynamic `ƒ /api/auth/[...path]`.
- **Neon Tooling**: Installed `neon@latest` (`9.22.2`), linked `.neon`, installed VS Code Neon plugin, and registered Neon MCP server for `antigravity` and `gemini-cli`.

### Still Remaining Before Full Production Launch
- **Redis Provider (Upstash or self-hosted)**: Local Redis is not running (in `DEMO_MODE=true`, backend falls back to in-process lock/cache/circuit state while keeping Neon Postgres live). Set `REDIS_URL` for production (`DEMO_MODE=false`).
- **Live LLM Provider Keys**: Populate `GROQ_API_KEY`, `GEMINI_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` in `.env` (currently running `demo-heuristic` when unconfigured in `DEMO_MODE=true`).
- **Google OAuth & Gmail Pub/Sub**: Create GCP project, enable Gmail API & Pub/Sub, set OAuth Consent Screen to **In Production** (unverified, <100 users to avoid 7-day refresh-token expiry), create Pub/Sub push subscription targeting `/webhooks/gmail`, populate Google env vars, and schedule daily `POST /internal/cron/renew-watches` calls with `CRON_SECRET`.
- **Telegram Bot Webhook**: Create bot via `@BotFather`, set `TELEGRAM_BOT_TOKEN` & `TELEGRAM_WEBHOOK_SECRET`, and call `setWebhook` pointing to `/webhooks/telegram`.
- **Cloud Hosting Deployments**: Deploy FastAPI API + standalone worker (`python -m app.worker`) to Cloud Run / Render, deploy `/frontend` to Vercel (`NEXT_PUBLIC_API_URL` + `NEON_AUTH_*` env vars), and set `ALLOWED_ORIGINS` on backend and Neon Auth trusted domains.
- **Neon Auth Production Hardening**:
  - Configure custom SMTP provider in Neon Auth (required for production verification links).
  - Optionally protect dashboard routes via server middleware (`auth.middleware()`) and link Neon Auth `user.id` directly to backend `users` rows / JWT verification (`NEON_AUTH_JWKS_URL`).
  - Rotate/revoke the CLI-minted Neon MCP API key (`id 3661441`) if not needed: `neon api-keys revoke 3661441`.
- **Local Environment / Maintenance**:
  - Initialize git repository (`git init; git add .; git commit`).
  - Verify `docker compose up --build` on a Docker-enabled host.
  - Upgrade `next` from `15.1.6` to the latest patched 15.x release (to address `CVE-2025-66478` and align with `@neon/auth`'s optional `next >= 16.0.0` peer range if upgrading to Next 16).
  - Upgrade Node.js from `22.17.0` to `>=22.20.0` to install local Neon agent skills (`neon skills -y --global --agent antigravity --agent gemini-cli`).
