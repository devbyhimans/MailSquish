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

---

## 7. Frontend Redesign Verification ("Obsidian Precision")

Completed a full visual & UX redesign of `/frontend` only (dark-first **Obsidian Precision** `#09090B` + **Porcelain Precision** light mode `#FAFAFA`, `Geist` + `Geist_Mono`, crisp sidebar workspace shell, 5 views, slide-over Email Inspector Drawer, and undo-enabled Toast stack). **Zero files modified in `/backend`, `/infra`, `lib/api.ts`, `lib/types.ts`, `lib/auth/*`, or `app/api/auth/[...path]/route.ts`.**

### Security Version Check
- `frontend/package.json` is already patched on `next@^15.5.31`, `react@^19.2.9`, `react-dom@^19.2.9`, and `eslint-config-next@^15.5.31` (clearing `CVE-2025-66478` / `CVE-2025-55182`).
- Removed `canvas-confetti` and `@types/canvas-confetti`.

### Modified, Added & Deleted Frontend Files
- **Deleted** (`frontend/components/jelly/`): `BouncyCard.tsx`, `JellyButton.tsx`, `JellyToggle.tsx`, `SquishBadge.tsx`, `index.ts`
- **Added** (`frontend/components/ui/`): `Badge.tsx`, `Button.tsx`, `Card.tsx`, `Drawer.tsx`, `EmailInspectorDrawer.tsx`, `EmptyState.tsx`, `LogoMark.tsx`, `Skeleton.tsx`, `Switch.tsx`, `ThemeToggle.tsx`, `Toast.tsx`, `index.ts`
- **Added** (`frontend/components/views/`): `SetupAccountView.tsx`
- **Modified**: `frontend/package.json`, `frontend/package-lock.json`, `frontend/tailwind.config.ts`, `frontend/app/globals.css`, `frontend/app/layout.tsx`, `frontend/app/icon.svg`, `frontend/app/page.tsx`, `frontend/components/views/OverviewView.tsx`, `frontend/components/views/DigestWizardView.tsx`, `frontend/components/views/SimulatorView.tsx`, `frontend/components/views/BrainRulesView.tsx`, `frontend/components/views/AuthPanel.tsx`
- **Leftover reference check**: Grep confirmed `0` remaining references to `components/jelly`, `canvas-confetti`, `JellyButton`, `BouncyCard`, `SquishBadge`, `JellyToggle`, `border-b-4`, `font-display`, `text-plum`, or `bg-cream`.

### Verbatim `npm run lint`, `npx tsc --noEmit`, and `npm run build` Output
```text
> mailsquish-frontend@1.0.0 lint
> eslint .


> mailsquish-frontend@1.0.0 build
> next build

   ▲ Next.js 15.5.31
   - Environments: .env.local

   Creating an optimized production build ...
 ✓ Compiled successfully in 11.5s
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/5) ...
   Generating static pages (1/5) 
   Generating static pages (2/5) 
   Generating static pages (3/5) 
 ✓ Generating static pages (5/5)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                     123 kB         225 kB
├ ○ /_not-found                            994 B         104 kB
├ ƒ /api/auth/[...path]                    123 B         103 kB
└ ○ /icon.svg                                0 B            0 B
+ First Load JS shared by all             103 kB
  ├ chunks/255-7494a9ede854e6b1.js       46.6 kB
  ├ chunks/4bd1b696-c023c6e3521b1417.js  54.2 kB
  └ other shared chunks (total)          1.96 kB


○  (Static)  prerendered as static content
ƒ  (Dynamic)  server-rendered on demand
```
*(Command exited with code `0`; `npx tsc --noEmit` produced zero errors; `eslint .` produced zero errors/warnings.)*

### Local SSR & End-to-End API Smoke Check
```text
FRONTEND SSR HTTP: 200 len=35323
HAS_ANTI_FLASH_SCRIPT: True
HAS_GEIST_FONT: True
ICON_SVG HTTP: 200
SIM_NEWSLETTER: status=processed stage=stage1 bucket=useless latency_ms=1
SIM_INTERVIEW: status=processed stage=stage2 bucket=interesting latency_ms=666
RULE_ADD: id=7f174e0a-4da2-4c48-b8db-425604e2dace pattern=qa@example.com action=vip
RULE_DEL: deleted=True
RESCUE: ok=True new_bucket=urgent
```

### Browser Check Status
- Automated `chrome_devtools` browser verification timed out waiting for Chrome's remote-debugging approval (`chrome://inspect/#remote-debugging` → click **Allow**), so interactive visual inspection of `1440px` / `390px` viewports and Dark/Light theme toggle should be confirmed manually once Chrome remote debugging is enabled (or directly on the Vercel preview deployment).

---

## 8. Auth Cutover, Live Integration Audit & Deployment Push

Replaced `@neon/auth` with unified **FastAPI Google OAuth 2.0 + signed `HttpOnly` session cookies** (HMAC-SHA256 JWT, 7-day TTL, CSRF `oauth_state` cookie, strict `Depends(get_current_user)` multi-tenant isolation on every `/api/*` endpoint) while preserving the **Obsidian Precision** UI and **Neon Postgres** database intact.

### 8.1 Verbatim `pytest -v` Output (14 Tests)
```text
============================= test session starts =============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\himan\Desktop\mailquish\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\himan\Desktop\mailquish\backend
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0, asyncio-1.5.0, respx-0.23.1
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=function, asyncio_default_test_loop_scope=function
collecting ... collected 14 items

tests/test_mailsquish.py::test_01_pubsub_idempotency PASSED              [  7%]
tests/test_mailsquish.py::test_02_skip_locked_concurrency PASSED         [ 14%]
tests/test_mailsquish.py::test_03_stale_history_cursor_recovery PASSED   [ 21%]
tests/test_mailsquish.py::test_04_stage1_deterministic_filter PASSED     [ 28%]
tests/test_mailsquish.py::test_05_prompt_injection_sanitization_and_invalid_json PASSED [ 35%]
tests/test_mailsquish.py::test_06_circuit_breaker_failover PASSED        [ 42%]
tests/test_mailsquish.py::test_07_all_providers_down_backoff_and_dlq PASSED [ 50%]
tests/test_mailsquish.py::test_08_token_encryption_security PASSED       [ 57%]
tests/test_mailsquish.py::test_09_telegram_feedback_loop PASSED          [ 64%]
tests/test_mailsquish.py::test_10_watch_renewal_and_safety_guards PASSED [ 71%]
tests/test_mailsquish.py::test_11_unauthenticated_api_rejected PASSED    [ 78%]
tests/test_mailsquish.py::test_12_multi_tenant_isolation PASSED          [ 85%]
tests/test_mailsquish.py::test_13_oauth_state_csrf_and_cookie_flags PASSED [ 92%]
tests/test_mailsquish.py::test_14_logout_invalidates_cookie PASSED       [100%]

======================= 14 passed, 6 warnings in 8.72s ========================
```
*(Warnings are harmless `httpx` deprecation notices for per-request `cookies=` in test helpers.)*

### 8.2 Verbatim Frontend `npm run lint`, `npm run build`, and `npx tsc --noEmit` Output
```text
> mailsquish-frontend@1.0.0 lint
> eslint .


> mailsquish-frontend@1.0.0 build
> next build

   ▲ Next.js 15.5.31
   - Environments: .env.local

   Creating an optimized production build ...
 ✓ Compiled successfully in 21.1s
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/5) ...
   Generating static pages (1/5) 
   Generating static pages (2/5) 
   Generating static pages (3/5) 
 ✓ Generating static pages (5/5)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                    57.8 kB         161 kB
├ ○ /_not-found                            994 B         104 kB
└ ○ /icon.svg                                0 B            0 B
+ First Load JS shared by all             103 kB
  ├ chunks/255-7494a9ede854e6b1.js       46.6 kB
  ├ chunks/4bd1b696-c023c6e3521b1417.js  54.2 kB
  └ other shared chunks (total)          1.96 kB


○  (Static)  prerendered as static content
```
*(Command exited with code `0`; `npx tsc --noEmit` exited `0` with zero errors. Bundle size dropped from `123 kB` / `225 kB` → **`57.8 kB` / `161 kB`** after removing `@neon/auth` and `canvas-confetti`.)*

### 8.3 Redacted Live Integration Health Table (Zero Raw Secrets)

| Integration | Env Vars | Status | Details |
|---|---|---|---|
| **Neon Postgres** | `DATABASE_URL` (`SET`), `DATABASE_URL_UNPOOLED` (`SET`) | **PASS** | Tables `['email_jobs', 'processed_emails', 'sender_rules', 'users']`, `missing=[]`, counts `{'email_jobs': 4, 'processed_emails': 4, 'sender_rules': 2, 'users': 2}` |
| **Upstash Redis** | `REDIS_URL` (`SET`) | **PASS** | `ping=True`, `lock_acquire=True`, `lock_coalesce=True`, `cb_roundtrip=CLOSED` |
| **Groq** | `GROQ_API_KEY` (`SET`), `GROQ_MODEL` (`openai/gpt-oss-20b`) | **PASS** | `valid_json=True`, `bucket=interesting`, `confidence=0.9` |
| **Gemini** | `GEMINI_API_KEY` (`SET`), `GEMINI_MODEL` (`gemini-3.5-flash-lite`) | **PASS** | `valid_json=True`, `bucket=urgent`, `confidence=1.0` |
| **Cloudflare AI** | `CLOUDFLARE_ACCOUNT_ID` / `TOKEN` (`SET`), `CF_MODEL` (`@cf/meta/llama-3.2-3b-instruct`) | **PASS** | `valid_json=True`, `bucket=interesting`, `confidence=0.8` |
| **Google OAuth** | `GOOGLE_CLIENT_ID`, `SECRET`, `REDIRECT_URI`, `PUBSUB_TOPIC` (all `SET`) | **PASS** | `GET /auth/google` → `HTTP 302`, `has_gmail_modify=True`, `has_state=True`, `sets_oauth_state_cookie=True` |
| **Telegram Bot** | `TELEGRAM_BOT_TOKEN` (`SET`) | **PASS** | `getMe` → `@mailsquish_notifications_bot` |

### 8.4 Authenticated Cookie Session + 3-Email Smoke Test Output
```text
GOOGLE_AUTH_REDIRECT: HTTP 302 has_gmail_modify=True has_state=True sets_oauth_state_cookie=True
DEMO_LOGIN: HTTP 200 has_session_cookie=True
AUTH_ME: HTTP 200 email=demo@mailsquish.local
  SMOKE [saas_newsletter]: HTTP 200 stage=stage1 bucket=useless confidence=0.97 provider=None latency_ms=361 action=archived_ai_filtered
  SMOKE [recruiter_interview]: HTTP 200 stage=stage2 bucket=interesting confidence=0.95 provider=groq latency_ms=631 action=left_in_inbox
  SMOKE [prompt_injection]: HTTP 200 stage=stage2 bucket=useless confidence=0.99 provider=groq latency_ms=619 action=archived_ai_filtered
```

### 8.5 Production Env Var Diff (Before Merging to `main`)

| Host | Action | Variable | Value / Note |
|---|---|---|---|
| **Render (`mailsquish-api`)** | **ADD** | `SESSION_SECRET` | Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| **Render (`mailsquish-api`)** | **ADD** | `FRONTEND_URL` | `https://mail-squish.vercel.app` |
| **Render (`mailsquish-api`)** | **ADD** | `COOKIE_SECURE` | `true` |
| **Render (`mailsquish-api`)** | **ADD** | `COOKIE_SAMESITE` | `lax` (with Vercel proxy) OR `none` (direct cross-origin) |
| **Render (`mailsquish-api`)** | **UPDATE** | `ALLOWED_ORIGINS` | `https://mail-squish.vercel.app` |
| **Render (`mailsquish-api`)** | **UPDATE** | `GOOGLE_REDIRECT_URI` | `https://mail-squish.vercel.app/auth/google/callback` (proxy) OR `https://mailsquish.onrender.com/auth/google/callback` (direct) |
| **Render (`mailsquish-api`)** | **UPDATE** | `GOOGLE_PUBSUB_AUDIENCE` | `https://mailsquish.onrender.com/webhooks/gmail` |
| **Render (`mailsquish-api`)** | **REMOVE** *(optional)* | `NEON_AUTH_BASE_URL`, `NEON_AUTH_JWKS_URL` | No longer used |
| **Vercel (`mail-squish`)** | **ADD** *(recommended)* | `BACKEND_INTERNAL_URL` | `https://mailsquish.onrender.com` (enables first-party `SameSite=Lax` cookies) |
| **Vercel (`mail-squish`)** | **UPDATE** | `NEXT_PUBLIC_API_URL` | Leave **empty/unset** if using `BACKEND_INTERNAL_URL` proxy; else `https://mailsquish.onrender.com` |
| **Vercel (`mail-squish`)** | **REMOVE** *(optional)* | `NEON_AUTH_BASE_URL`, `NEON_AUTH_JWKS_URL`, `NEON_AUTH_COOKIE_SECRET` | No longer used |

### 8.6 Security Audit & Safe Push Status
- **Tracked `.env*` files**: `0`
- **Tracked secret matches** (`gsk_`, `AIza`, `GOCSPX-`, non-placeholder `postgresql://`, `rediss://`, `NEON_AUTH_COOKIE_SECRET`): **`0` matches**
- **Pushed Branch**: `feat/obsidian-oauth` (kept off `main` intentionally so live Render/Vercel production does not redeploy before `SESSION_SECRET`, `FRONTEND_URL`, `COOKIE_SECURE`, and `COOKIE_SAMESITE` are added on Render).

---

## 9. Consumer Product V2 Verification

Upgraded **MailSquish** from a technical demo into a calm, consumer-ready product across database, backend triage engine, Telegram alerts/Daily Brief, and a 4-tab jargon-free **Obsidian Precision** frontend — without dropping any live Neon Postgres data or weakening any distributed systems or security guarantees.

### 9.1 Strictly Additive Migration (`backend/migrations/002_product_v2.sql`)
- Updated `PostgresRedisStore.run_migrations()` in `backend/app/db.py` to execute all `backend/migrations/*.sql` files in sorted order (`001_init.sql`, then `002_product_v2.sql`).
- Applied idempotently **twice** against live Neon Postgres (`DATABASE_URL_UNPOOLED`) — zero drops, zero data loss:
```text
TABLES: ['email_jobs', 'processed_emails', 'sender_rules', 'users']
USER_V2_COLS_PRESENT: ['category_prefs', 'digest_enabled', 'digest_hour', 'keyword_boosters', 'last_digest_sent_at', 'paused_until', 'quiet_end_hour', 'quiet_hours_enabled', 'quiet_start_hour', 'safe_mode', 'user_timezone', 'work_domain']
USER_V2_COLS_MISSING: []
PROCESSED_V2_COLS_MISSING: []
SENDER_RULES_BY_ACTION: [('always_skip', 2), ('super_important', 1)]
ROW_COUNT users: 4
ROW_COUNT sender_rules: 3
ROW_COUNT email_jobs: 12
ROW_COUNT processed_emails: 12
MIGRATION_002_IDEMPOTENT_OK
```

### 9.2 Backend `pytest -v` Output (21 Tests)
```text
tests/test_mailsquish.py::test_01_pubsub_idempotency PASSED              [  4%]
tests/test_mailsquish.py::test_02_skip_locked_concurrency PASSED         [  9%]
tests/test_mailsquish.py::test_03_stale_history_cursor_recovery PASSED   [ 14%]
tests/test_mailsquish.py::test_04_stage1_deterministic_filter PASSED     [ 19%]
tests/test_mailsquish.py::test_05_prompt_injection_sanitization_and_invalid_json PASSED [ 23%]
tests/test_mailsquish.py::test_06_circuit_breaker_failover PASSED        [ 28%]
tests/test_mailsquish.py::test_07_all_providers_down_backoff_and_dlq PASSED [ 33%]
tests/test_mailsquish.py::test_08_token_encryption_security PASSED       [ 38%]
tests/test_mailsquish.py::test_09_telegram_feedback_loop PASSED          [ 42%]
tests/test_mailsquish.py::test_10_watch_renewal_and_safety_guards PASSED [ 47%]
tests/test_mailsquish.py::test_11_unauthenticated_api_rejected PASSED    [ 52%]
tests/test_mailsquish.py::test_12_multi_tenant_isolation PASSED          [ 57%]
tests/test_mailsquish.py::test_13_oauth_state_csrf_and_cookie_flags PASSED [ 61%]
tests/test_mailsquish.py::test_14_logout_invalidates_cookie PASSED       [ 66%]
tests/test_mailsquish.py::test_15_token_refresh_and_telegram_start PASSED [ 71%]
tests/test_mailsquish.py::test_16_four_tier_sender_rules PASSED          [ 76%]
tests/test_mailsquish.py::test_17_work_domain_direct_vs_cc PASSED        [ 80%]
tests/test_mailsquish.py::test_18_safe_mode_vs_auto_clean PASSED         [ 85%]
tests/test_mailsquish.py::test_19_pause_and_quiet_hours PASSED           [ 90%]
tests/test_mailsquish.py::test_20_daily_digest_rollup_and_thread_stripping PASSED [ 95%]
tests/test_mailsquish.py::test_21_preview_recent_is_readonly PASSED      [100%]
======================= 21 passed, 8 warnings in 6.41s ========================
```

### 9.3 Frontend Verification (`lint`, `tsc`, `build`)
```text
> mailsquish-frontend@1.0.0 lint
> eslint .
(0 errors, 0 warnings)

npx tsc --noEmit
(exit 0)

Route (app)                                 Size  First Load JS
┌ ○ /                                    15.2 kB         161 kB
├ ○ /_not-found                            994 B         104 kB
├ ○ /icon.svg                                0 B            0 B
└ ○ /privacy                             3.59 kB         150 kB
+ First Load JS shared by all             103 kB
```

### 9.4 Jargon & Secret Audits
- **Frontend jargon audit** (`Rescue to VIP`, `Interest Brain`, `Filtered Digest`, `Circuit Breaker`, `Stage 1`, `DLQ`, `latency_ms`, `Raw JSON`, `watch_expires`, `SimulatorView`, `Prompt Injection` across `frontend/app/` and `frontend/components/`): **`JARGON_AUDIT_CLEAN: 0 matches`**
- **Tracked-file secret scan** (`gsk_`, `AIza`, `GOCSPX-`, `rediss://`, `postgresql://`, `.env.local`): **`SECRET_SCAN_CLEAN: 0 matches`**
- **New Daily Brief Cron**: `.github/workflows/daily-digest.yml` (runs hourly `0 * * * *`, posts to `/internal/cron/daily-digest` using `APP_URL` fallback to `https://mailsquish.onrender.com` and `CRON_SECRET`).
- **Windows / Slim Container Timezone Fix**: Added `tzdata>=2024.1` to `backend/requirements.txt` and graceful `timezone.utc` fallback in `pipeline.py` and `main.py`.

---

## 10. CTO Audit Remediation & Hardening Verification (2026-12-23)

All Critical, High, and Medium findings from the production audit were closed while preserving 100% of Product V2 features and the current Obsidian / Porcelain Precision theme (`HEAD` `954be9f`, including custom `<Select />` popover).

### 10.1 Key Security, Reliability & Architecture Changes
- **Telegram Auth & Ownership**: Removed raw `/start <email>` account linking in `backend/app/routers/webhooks.py`; single-use random tokens (`secrets.token_urlsafe(24)`) are consumed atomically via Redis `GETDEL` (Lua fallback). `handle_telegram_callback()` requires `callback_query.message.chat.id` and resolves owner strictly by `telegram_chat_id` before scoped lookup.
- **Fail-Closed Secrets & Admin Endpoints**: Added `validate_production_secrets()` in `backend/app/config.py` (raises `RuntimeError` when `DEMO_MODE=false` and required secrets are missing). Replaced secret equality checks with `hmac.compare_digest`. Moved `POST /api/router/reset` strictly behind `X-Cron-Secret`. Restricted `POST /api/simulate-email` to `DEMO_MODE=true` using `process_job_by_id()`.
- **Local Pub/Sub JWKS Verification**: Replaced remote `tokeninfo` HTTP call in `backend/app/security.py` with cached RS256 JWKS verification via `PyJWKClient` executed in `asyncio.to_thread()`.
- **OAuth Refresh Token Preservation & Reconnect UX**: `GET /auth/google/callback` preserves prior `refresh_token` when Google omits it on re-login and clears `gmail_needs_reconnect`. Added `role="alert"` **Reconnect Gmail** banner in `HomeView.tsx` and action button in `SettingsView.tsx`.
- **Queue Reliability & Sync Hardening**: Added `backend/migrations/003_hardening.sql` (`schema_migrations`, `processed_emails.telegram_sent_at`, `users.gmail_needs_reconnect`, composite indexes), advisory-locked migration runner, stuck-job visibility-timeout reaper (`reclaim_stale_jobs`), `asyncio.Event` worker wakeup, token-owned Lua sync locks + `sync:dirty` follow-up loop, paginated `history.list`, and `GmailRateLimitError` backoff.
- **ATS-Safe Stage 1 & Alert Idempotency**: `List-Unsubscribe` alone no longer auto-archives recruiter/ATS/security mail in Stage 1 (`HIGH_SIGNAL_SENDER_DOMAINS` + `HIGH_SIGNAL_SUBJECT_TERMS`). Telegram alerts are guarded by `telegram_sent_at` to prevent duplicates on retry.
- **Modularization & Ops**: Split monolithic `backend/app/main.py` into `logging_utils.py`, `deps.py`, and `routers/{auth,webhooks,cron,emails,settings}.py`; pinned all `backend/requirements.txt` dependencies with `==`; added `backend/evals/` (60 labeled emails), `backend/tests/test_postgres_redis_integration.py`, and `.github/workflows/ci.yml`.
- **In-Memory Parity Fixes Caught by Tests**: Removed stray duplicate `self.pool` method shadows for `claim_job_by_id`/`reclaim_stale_jobs` inside `InMemoryDemoStore`, and added `oauth_token_enc IS NOT NULL` check to `InMemoryDemoStore.get_expiring_watches()`.

### 10.2 Live Neon Postgres Migration (`003_hardening.sql` — Run Twice Idempotently)
```text
BEFORE_COUNTS: {'users': 4, 'sender_rules': 3, 'email_jobs': 92, 'processed_emails': 91}
AFTER_COUNTS: {'users': 4, 'sender_rules': 3, 'email_jobs': 92, 'processed_emails': 91}
SCHEMA_MIGRATIONS: ['001_init.sql', '002_product_v2.sql', '003_hardening.sql']
NEW_COLUMNS: ['processed_emails.telegram_sent_at', 'users.gmail_needs_reconnect']
NEW_INDEXES: ['idx_email_jobs_processing_locked', 'idx_email_jobs_user_status_created']
STATUS: PASS (003_hardening.sql applied twice idempotently, zero data loss)
```

### 10.3 Backend Automated Test Suite (`pytest -v`)
```text
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0
collecting ... collected 32 items
tests/test_mailsquish.py::test_01_pubsub_idempotency PASSED              [  3%]
...
tests/test_mailsquish.py::test_21_preview_recent_is_readonly PASSED      [ 65%]
tests/test_mailsquish.py::test_22_telegram_raw_email_rejected PASSED     [ 68%]
tests/test_mailsquish.py::test_23_telegram_token_single_use_concurrent PASSED [ 71%]
tests/test_mailsquish.py::test_24_telegram_callback_chat_id_ownership PASSED [ 75%]
tests/test_mailsquish.py::test_25_fail_closed_production_secrets PASSED  [ 78%]
tests/test_mailsquish.py::test_26_router_reset_requires_cron_secret PASSED [ 81%]
tests/test_mailsquish.py::test_27_oauth_relogin_preserves_refresh_token PASSED [ 84%]
tests/test_mailsquish.py::test_28_stuck_job_reaper PASSED                [ 87%]
tests/test_mailsquish.py::test_29_lua_lock_ownership_and_sync_dirty PASSED [ 90%]
tests/test_mailsquish.py::test_30_history_pagination_and_null_watch_expiry PASSED [ 93%]
tests/test_mailsquish.py::test_31_ats_list_unsubscribe_safe_and_telegram_idempotent PASSED [ 96%]
tests/test_postgres_redis_integration.py::test_pg_redis_migrations_queue_locks_and_tokens SKIPPED [100%]
======================= 31 passed, 1 skipped in 17.34s ========================
```
*(Zero warnings. `test_postgres_redis_integration.py` skips locally without Docker and runs against real `postgres:16-alpine` + `redis:7-alpine` in `.github/workflows/ci.yml`.)*

### 10.4 Classification Eval Harness (`offline` + Verified `live` + Cloudflare Probe)
```text
=== MailSquish Eval Scorecard (mode=offline, n=60) ===
Accuracy          : 90.0%
Urgent Recall     : 85.0%
Useless Precision : 100.0%
Macro F1          : 89.9%
Stage 1 Hit Rate  : 25.0%
Latency p50 / p95 : 6.8ms / 9.8ms
Providers used    : {'demo-heuristic': 45}
```

#### Cloudflare 3rd-Fallback 1-Shot Live Probe (`@cf/google/gemma-4-26b-a4b-it`)
Replaced retired `@cf/meta/llama-3.2-3b-instruct` (HTTP 410 as of 2026-11-20) with `@cf/google/gemma-4-26b-a4b-it`; added `response_format: {"type": "json_object"}`, `temperature: 0.0`, dual `result.response` / `result.choices[0].message.content` parsing, and immediate circuit-open on HTTP `410`.
```text
model=@cf/google/gemma-4-26b-a4b-it configured=True
latency_ms=16870.3
valid_json=True
bucket=urgent confidence=1.0 category=jobs
summary=Acme Corp is inviting you to a technical interview for a Backend Engineer position.
action_needed=Reply to confirm
```

#### Verified Live 60-Email Scorecard (`python -m evals.run_eval --mode live`, paced 1-call-per-email)
```text
=== MailSquish Eval Scorecard (mode=live, n=60) ===
Accuracy          : 96.7%
Urgent Recall     : 100.0%
Useless Precision : 100.0%
Macro F1          : 96.5%
Stage 1 Hit Rate  : 25.0%
Latency p50 / p95 : 1023.9ms / 9965.3ms
Providers used    : {'groq': 30, 'gemini': 14, 'cloudflare': 1}

Confusion Matrix (rows=truth, cols=pred):
  truth/pred     urgent  interesting    useless
      urgent         20            0          0
 interesting          2           16          0
     useless          0            0         22

Mismatches (2):
  - [i05] interesting -> urgent (stage2) | Update on your application for Software Engineer
  - [i09] interesting -> urgent (stage2) | PR #482 comment: Looks good to me!
```
*(All 3 providers exercised live via circuit-breaker failover; 0 missed urgent emails, 0 false archives. Note: recommend setting `LLM_TIMEOUT_SECONDS=25` in Render so Cloudflare cold starts complete cleanly.)*

### 10.5 Frontend Verification (`lint`, `tsc`, `build`) & Scans
```text
> mailsquish-frontend@1.0.0 lint
> eslint .
(0 errors, 0 warnings)

npx tsc --noEmit
(exit 0)

Route (app)                                 Size  First Load JS
┌ ○ /                                    15.6 kB         163 kB
├ ○ /_not-found                            994 B         104 kB
├ ○ /icon.svg                                0 B            0 B
└ ○ /privacy                             3.59 kB         151 kB
+ First Load JS shared by all             103 kB
```
- **UI jargon scan** (`frontend/app/` and `frontend/components/`): **`0` matches**
- **`setInterval` polling check** (`frontend/app/page.tsx`): **`0` matches**
- **Tracked-file secret scan** (excluding `.env.example` and docs placeholder patterns): **`0` real secrets found**
