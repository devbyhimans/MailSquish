# MailSquish — Setup & Self-Hosting Guide

This guide walks through **local development** (zero API keys needed), **Docker Compose**, **CI/eval testing**, and **full $0/month production deployment** across Neon Postgres, Upstash Redis, Google Cloud (OAuth + Gmail API + Pub/Sub), free LLM providers, Telegram, Render, Vercel, and GitHub Actions.

---

## 1. Prerequisites

- **Python** `3.12+` (tested through `3.14`)
- **Node.js** `22+` and `npm`
- **Git**
- **Docker** (optional, for `infra/docker-compose.yml` or local PG16/Redis 7 integration testing)

---

## 2. Local Development Setup

### Option A: Zero-Infra Demo Mode (Fastest — No Keys Required)

```bash
git clone https://github.com/devbyhimans/MailSquish.git
cd MailSquish
cp .env.example .env.local
```

Start the FastAPI backend with an in-memory replica of Postgres + Redis and the embedded triage worker:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
DEMO_MODE=true USE_IN_MEMORY_DEMO_STORE=true RUN_EMBEDDED_WORKER=true uvicorn app.main:app --reload --port 8000
```

> **Windows PowerShell syntax:**
> ```powershell
> $env:DEMO_MODE="true"; $env:USE_IN_MEMORY_DEMO_STORE="true"; $env:RUN_EMBEDDED_WORKER="true"; uvicorn app.main:app --reload --port 8000
> ```

Start the Next.js frontend in a second terminal:

```bash
cd frontend
npm install --legacy-peer-deps
npm run dev
```

Visit `http://localhost:3000` and click **Try interactive demo**.

### Option B: Local Docker Compose (Postgres 16 + Redis 7 + API + Worker + Frontend)

```bash
cd infra
docker compose up --build
```

Services started:
- `postgres` (`5432`) — PostgreSQL 16 (API startup runs advisory-locked migrations `001_init.sql`, `002_product_v2.sql`, and `003_hardening.sql`)
- `redis` (`6379`) — Redis 7
- `api` (`8000`) — FastAPI backend
- `worker` — Dedicated `python -m app.worker` container
- `frontend` (`3000`) — Next.js standalone build proxying to `http://api:8000`

### Running Tests, Real DB Integration Tests & Evaluation Harness

```bash
# 1. Backend unit tests (31 tests; PG16/Redis 7 integration test skips unless env vars are set)
cd backend
pytest -v

# 2. Real PostgreSQL 16 + Redis 7 integration test (optional locally; automatic in CI)
TEST_DATABASE_URL="postgresql://mailsquish:mailsquish@localhost:5432/mailsquish_test" \
TEST_REDIS_URL="redis://localhost:6379/0" \
pytest -v tests/test_postgres_redis_integration.py

# 3. 60-email classification evaluation harness
python -m evals.run_eval --mode offline            # CI-safe heuristic baseline
python -m evals.run_eval --mode live --delay 2.1   # Live Groq -> Gemini -> Cloudflare run

# 4. Frontend: lint, TypeScript check, and production build
cd ../frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## 3. Full $0/month Production Deployment

### Step 1 — Neon Postgres (Database)
1. Create a free project at [neon.tech](https://neon.tech) near your backend region.
2. Copy **both** connection strings:
   - **Pooled** (`-pooler` hostname) → `DATABASE_URL`
   - **Direct** (unpooled) → `DATABASE_URL_UNPOOLED`
3. Migrations (`001_init.sql`, `002_product_v2.sql`, `003_hardening.sql`) run automatically on startup via `DATABASE_URL_UNPOOLED` inside a Postgres session advisory lock (`pg_advisory_lock(74839201)`) tracked in `schema_migrations`.

### Step 2 — Upstash Redis (Locks, Cache, Rate Limits & Circuit Breakers)
1. Create a free Redis database at [upstash.com](https://upstash.com).
2. Copy the **TCP TLS** URL (starts with `rediss://`, **not** the REST `https://` URL) → `REDIS_URL`.

### Step 3 — Google Cloud Console (Gmail API, OAuth & Pub/Sub)
1. Create a project in [Google Cloud Console](https://console.cloud.google.com).
2. Enable **Gmail API** and **Cloud Pub/Sub API**.
3. Configure **Google Auth Platform / OAuth Consent Screen**:
   - **User Type:** External
   - **Branding:** App Name (`MailSquish`), Support Email, Homepage (`https://your-app.vercel.app`), Privacy Policy (`https://your-app.vercel.app/privacy`), Authorized Domain (`your-app.vercel.app`).
   - **Scopes:** `openid`, `email`, `profile`, `https://www.googleapis.com/auth/gmail.modify` (never delete scopes).
   - **Publishing Status:** **Publish app** (**In Production**) so refresh tokens do not expire every 7 days. Unverified mode supports up to **100 lifetime users**.
4. Create an **OAuth 2.0 Client ID** (Web application):
   - **Authorized JavaScript origins:** `https://your-app.vercel.app`, `http://localhost:3000`
   - **Authorized redirect URIs:**
     - `https://your-app.vercel.app/auth/google/callback` *(recommended with Vercel proxy)*
     - `http://localhost:8000/auth/google/callback` *(local OAuth)*
   - Save `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
5. Create a **Cloud Pub/Sub Topic** (e.g., `mailsquish-gmail`):
   - Set `GOOGLE_PUBSUB_TOPIC=projects/<YOUR_PROJECT_ID>/topics/mailsquish-gmail`.
   - Grant principal `gmail-api-push@system.gserviceaccount.com` the role **Pub/Sub Publisher**.
6. Create a **Pub/Sub Push Subscription**:
   - **Delivery type:** **Push** → `https://your-backend.onrender.com/webhooks/gmail`
   - **Enable authentication (OIDC):** Checked (`GOOGLE_PUBSUB_SERVICE_ACCOUNT`, `GOOGLE_PUBSUB_AUDIENCE=https://your-backend.onrender.com/webhooks/gmail`).
   - **Enable payload wrapping:** Checked.

### Step 4 — Free Cloud LLM API Keys
Configure at least one provider (all three recommended for automatic failover):
1. **Groq (Primary):** [console.groq.com](https://console.groq.com) → `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`.
2. **Google Gemini (Fallback 1):** [aistudio.google.com](https://aistudio.google.com) → `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`.
3. **Cloudflare Workers AI (Fallback 2):** [dash.cloudflare.com](https://dash.cloudflare.com) → `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CF_MODEL=@cf/google/gemma-4-26b-a4b-it`.
   > **Timeout Tip:** Because `@cf/google/gemma-4-26b-a4b-it` takes ~17s on cold start, set `LLM_TIMEOUT_SECONDS=25` on Render so Cloudflare fallback completes reliably.

### Step 5 — Telegram Bot & Webhook
1. Message [@BotFather](https://t.me/BotFather) → `/newbot` → copy `TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME` (without `@`).
2. Generate `TELEGRAM_WEBHOOK_SECRET`:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
3. Register the webhook:
   ```bash
   curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
     -H "Content-Type: application/json" \
     -d '{
       "url": "https://your-backend.onrender.com/webhooks/telegram",
       "secret_token": "<TELEGRAM_WEBHOOK_SECRET>"
     }'
   ```
4. Users connect securely in one click from **Settings → Telegram Alerts → Link Telegram** (single-use `GETDEL` token).

### Step 6 — Backend Deployment (Render Free Docker Web Service)
Generate required fail-closed secrets:
```bash
python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"  # TOKEN_ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                               # SESSION_SECRET
python -c "import secrets; print(secrets.token_urlsafe(32))"                               # CRON_SECRET
```
*(FastAPI refuses to start when `DEMO_MODE=false` if `TOKEN_ENCRYPTION_KEY`, `SESSION_SECRET`, `CRON_SECRET`, or `TELEGRAM_WEBHOOK_SECRET` [when `TELEGRAM_BOT_TOKEN` is set] is missing.)*

Create a **Web Service** on [render.com](https://render.com):
- **Root Directory:** `backend`, **Runtime:** `Docker`, **Instance:** Free
- Set `DEMO_MODE=false`, `USE_IN_MEMORY_DEMO_STORE=false`, `RUN_EMBEDDED_WORKER=true`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `FRONTEND_URL=https://your-app.vercel.app`, `ALLOWED_ORIGINS=https://your-app.vercel.app`, `GOOGLE_REDIRECT_URI=https://your-app.vercel.app/auth/google/callback`, and `LLM_TIMEOUT_SECONDS=25`.
- Verify `https://your-backend.onrender.com/health` returns `"status": "ok"` and `"store_type": "neon_postgres_redis"`.

### Step 7 — Frontend Deployment (Vercel)
Import your repo on [vercel.com](https://vercel.com) with **Root Directory** = `frontend`.
- **Recommended (First-Party Cookie Proxy):** Set `BACKEND_INTERNAL_URL=https://your-backend.onrender.com` and leave `NEXT_PUBLIC_API_URL` empty. `frontend/next.config.ts` rewrites `/api/v1/*`, `/auth/*`, and `/health` to Render.
- **Direct Cross-Origin Alternative:** Set `NEXT_PUBLIC_API_URL=https://your-backend.onrender.com`, leave `BACKEND_INTERNAL_URL` empty, and set `COOKIE_SAMESITE=none` + `COOKIE_SECURE=true` on Render.

### Step 8 — GitHub Actions Workflows (CI + Crons)
Add these repository secrets under **Settings → Secrets and variables → Actions**:
- `CRON_SECRET` — exact match to Render's `CRON_SECRET`
- `APP_URL` — your backend URL (e.g., `https://your-backend.onrender.com`; falls back to `https://mailsquish.onrender.com` if unset)

Three workflows ship in `.github/workflows/`:
1. **`ci.yml`** — runs on every push/PR to `main`: `backend-ci` (real `postgres:16-alpine` + `redis:7-alpine`, `pytest -v`, offline eval smoke test) and `frontend-ci` (`npm ci --legacy-peer-deps`, `lint`, `tsc --noEmit`, `build`).
2. **`renew-watches.yml`** — daily at `03:17 UTC`: wakes Render (`/health` 10×10s with `--max-time 90 --retry 2`) and calls `POST /internal/cron/renew-watches` (also auto-registers users with `watch_expires_at IS NULL`).
3. **`daily-digest.yml`** — hourly at `:00`: wakes Render and calls `POST /internal/cron/daily-digest`.

---

## 4. Environment Variable Reference

Every variable read by `backend/app/config.py`, `.env.example`, and `frontend/`:

| Variable | Fail-Closed in Prod? | Default | Example | Description |
| --- | :---: | --- | --- | --- |
| `APP_ENV` | No | `development` | `production` | Runtime environment label. |
| `DEMO_MODE` | Yes | `true` | `false` | Enables demo login, simulator, in-memory fallbacks, and heuristic classifier only when `true`. |
| `LOG_LEVEL` | No | `INFO` | `INFO` | Structured JSON log level. |
| `FRONTEND_URL` | Yes | `http://localhost:3000` | `https://your-app.vercel.app` | OAuth redirect target & Telegram reply link base. |
| `ALLOWED_ORIGINS` | Yes | `http://localhost:3000` | `https://your-app.vercel.app` | Comma-separated explicit CORS allowlist (`*` stripped). |
| `SESSION_SECRET` | **Yes (startup)** | *(ephemeral in demo)* | `<48-byte urlsafe>` | HS256 signing key for `mailsquish_session` cookies. |
| `COOKIE_SECURE` | Yes | `false` | `true` | Sets `Secure` cookie flag (HTTPS only). |
| `COOKIE_SAMESITE` | Yes | `lax` | `lax` | `lax` (Vercel proxy) or `none` (direct cross-origin). |
| `DATABASE_URL` | Yes | `postgresql://.../mailsquish` | `postgresql://...-pooler.../neondb?sslmode=require` | Pooled Postgres DSN (`statement_cache_size=0` on `-pooler`). |
| `DATABASE_URL_UNPOOLED` | Recommended | `""` | `postgresql://.../neondb?sslmode=require` | Direct Postgres DSN for advisory-locked migrations. |
| `NEON_BRANCH` | No | `""` | `production` | Optional metadata surfaced in `/health`. |
| `NEON_BRANCH_ID` | No | `""` | `br-xxx` | Optional Neon branch ID. |
| `REDIS_URL` | Yes | `redis://localhost:6379/0` | `rediss://default:<pwd>@<host>:6379` | Redis TCP TLS URL for locks, tokens, rate limits, cache, circuits. |
| `USE_IN_MEMORY_DEMO_STORE` | No | `false` | `false` | In-memory store for local demo / unit tests. |
| `TOKEN_ENCRYPTION_KEY` | **Yes (startup)** | *(ephemeral in demo)* | `<32-byte base64>` | AES-256-GCM key encrypting `users.oauth_token_enc` (exact 32 bytes). |
| `CRON_SECRET` | **Yes (startup)** | `""` | `<32-byte urlsafe>` | Checked via `hmac.compare_digest` on `/internal/cron/*` and `/api/router/reset`. |
| `GOOGLE_CLIENT_ID` | Yes | `""` | `<id>.apps.googleusercontent.com` | Google OAuth 2.0 Web Client ID. |
| `GOOGLE_CLIENT_SECRET` | Yes | `""` | `<secret>` | Google OAuth 2.0 Web Client Secret. |
| `GOOGLE_REDIRECT_URI` | Yes | `http://localhost:8000/auth/google/callback` | `https://your-app.vercel.app/auth/google/callback` | Exact callback URI registered in Google Cloud Console. |
| `GOOGLE_PUBSUB_TOPIC` | Yes | `""` | `projects/<proj>/topics/mailsquish-gmail` | Pub/Sub topic passed to Gmail `users.watch`. |
| `GOOGLE_PUBSUB_AUDIENCE` | Yes | `""` | `https://your-backend.onrender.com/webhooks/gmail` | Expected `aud` claim on Pub/Sub OIDC JWTs. |
| `GOOGLE_PUBSUB_SERVICE_ACCOUNT` | Yes | `""` | `<sa>@<proj>.iam.gserviceaccount.com` | Expected `email` claim on Pub/Sub OIDC JWTs. |
| `LLM_TIMEOUT_SECONDS` | No | `12.0` | `25` | Per-provider HTTP timeout (`25` recommended for Cloudflare cold start). |
| `CIRCUIT_BREAKER_OPEN_SECONDS` | No | `60` | `60` | Default cooldown when a circuit trips `OPEN`. |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | No | `3` | `3` | Consecutive `5xx`/timeouts before tripping `OPEN`. |
| `GROQ_API_KEY` | Recommended | `""` | `<key>` | Groq API key (Provider 1). |
| `GROQ_BASE_URL` | No | `https://api.groq.com/openai/v1` | `https://api.groq.com/openai/v1` | Groq OpenAI-compatible base URL. |
| `GROQ_MODEL` | With Groq | `""` | `openai/gpt-oss-20b` | Model ID (loaded from env). |
| `GEMINI_API_KEY` | Recommended | `""` | `<key>` | Google Gemini API key (Provider 2). |
| `GEMINI_BASE_URL` | No | `https://generativelanguage.googleapis.com/v1beta` | `https://generativelanguage.googleapis.com/v1beta` | Gemini API base URL. |
| `GEMINI_MODEL` | With Gemini | `""` | `gemini-3.5-flash-lite` | Model ID (loaded from env). |
| `CLOUDFLARE_ACCOUNT_ID` | Optional | `""` | `<account-id>` | Cloudflare account ID (Provider 3). |
| `CLOUDFLARE_API_TOKEN` | Optional | `""` | `<token>` | Cloudflare Workers AI token (Provider 3). |
| `CLOUDFLARE_BASE_URL` | No | `https://api.cloudflare.com/client/v4` | `https://api.cloudflare.com/client/v4` | Cloudflare API base URL. |
| `CF_MODEL` | With CF | `""` | `@cf/google/gemma-4-26b-a4b-it` | Model ID (loaded from env). |
| `TELEGRAM_BOT_TOKEN` | Optional | `""` | `<bot-token>` | Telegram Bot API token from `@BotFather`. |
| `TELEGRAM_BOT_USERNAME` | Optional | `""` | `your_mailsquish_bot` | Cached bot username for deep links (auto-fetched via `getMe` if blank). |
| `TELEGRAM_WEBHOOK_SECRET` | **Yes if bot set** | `""` | `<secret>` | Checked via `hmac.compare_digest` on `X-Telegram-Bot-Api-Secret-Token`. |
| `TELEGRAM_DEFAULT_CHAT_ID` | Optional | `""` | `<chat-id>` | Optional fallback chat ID. |
| `RUN_EMBEDDED_WORKER` | Render Free | `false` | `true` | Runs the event-driven worker inside the FastAPI process. |
| `WORKER_CONCURRENCY` | No | `4` | `4` | Concurrent tasks in standalone `python -m app.worker`. |
| `WORKER_POLL_INTERVAL_SECONDS` | No | `0.25` | `0.25` | Poll interval in standalone mode. |
| `WORKER_IDLE_POLL_SECONDS` | No | `30.0` | `30` | Idle sleep fallback between `asyncio.Event` wakeups. |
| `WORKER_MAX_ATTEMPTS` | No | `5` | `5` | Attempts before routing a job to `dlq`. |
| `WORKER_STALE_JOB_SECONDS` | No | `300` | `300` | Visibility timeout before reaper reclaims stuck `processing` jobs. |
| `CLASSIFICATION_ARCHIVE_THRESHOLD` | No | `0.80` | `0.80` | Minimum confidence to clean `useless` mail (lower → `uncertain`). |
| `API_RATE_LIMIT_PER_MINUTE` | No | `60` | `60` | Per-user sliding-window limit on `/api/*`. |
| `PREVIEW_RATE_LIMIT_PER_MINUTE` | No | `10` | `10` | Per-user sliding-window limit on `POST /api/preview-recent`. |
| `AUTH_RATE_LIMIT_PER_MINUTE` | No | `20` | `20` | Per-IP sliding-window limit on `/auth/google*`. |
| `BACKEND_INTERNAL_URL` *(Frontend)* | Recommended | `""` | `https://your-backend.onrender.com` | Server-side Next.js rewrite target for first-party cookies. |
| `NEXT_PUBLIC_API_URL` *(Frontend)* | Direct only | `""` | `http://localhost:8000` | Leave empty on Vercel when using `BACKEND_INTERNAL_URL`. |

---

## 5. Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| **Render crashes on startup (`Missing required production secrets`)** | `DEMO_MODE=false` with missing `TOKEN_ENCRYPTION_KEY`, `SESSION_SECRET`, `CRON_SECRET`, or `TELEGRAM_WEBHOOK_SECRET`. | Add all required secrets in Render Environment settings and redeploy. |
| **`Cloudflare` times out during failover** | `@cf/google/gemma-4-26b-a4b-it` cold start takes ~17s vs default `12s` timeout. | Set `LLM_TIMEOUT_SECONDS=25` on Render. |
| **`redirect_uri_mismatch` on Google login** | `GOOGLE_REDIRECT_URI` doesn't exactly match Google Cloud Console. | Match scheme, host, and path character-for-character. |
| **`401 Unauthorized` right after login** | Cross-origin cookie blocked with `COOKIE_SAMESITE=lax`. | Prefer `BACKEND_INTERNAL_URL` on Vercel with `NEXT_PUBLIC_API_URL` empty. |
| **`429 Too Many Requests`** | Hit sliding-window limit (`60`/min user, `10`/min preview, `20`/min IP auth). | Respect `Retry-After` header and retry shortly. |
| **No real Gmail push arriving** | Gmail API disabled, missing `gmail-api-push@system.gserviceaccount.com` Publisher role, or Pull instead of Push subscription. | Re-check Step 3.5 & 3.6 and verify payload wrapping is enabled. |
| **`Redis unavailable` on startup** | Upstash REST URL (`https://...`) used instead of TCP TLS (`rediss://...`). | Copy the `rediss://` connection string from Upstash. |
| **`ZoneInfoNotFoundError` on Windows** | OS lacks IANA tzdata files. | Run `pip install -r requirements.txt` (includes pinned `tzdata`). |
