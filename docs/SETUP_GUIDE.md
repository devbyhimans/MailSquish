# MailSquish — Setup & Self-Hosting Guide

This guide walks through **local development** (zero API keys needed), **Docker Compose**, and **full $0/month production deployment** across Neon Postgres, Upstash Redis, Google Cloud (OAuth + Gmail API + Pub/Sub), free LLM providers, Telegram, Render, Vercel, and GitHub Actions.

---

## 1. Prerequisites

- **Python** `3.12+` (tested through `3.14`)
- **Node.js** `22+` and `npm`
- **Git**
- **Docker** (optional, for `infra/docker-compose.yml`)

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
npm install
npm run dev
```

Visit `http://localhost:3000` and click **Try interactive demo**. In `DEMO_MODE=true`, you can test the full UI, **Preview my last 5 emails** (sample inbox), **Priorities**, **Cleaned**, **Settings**, and **Pause/Resume** with no external credentials.

### Option B: Local Docker Compose (Postgres 16 + Redis 7 + API + Worker + Frontend)

```bash
cd infra
docker compose up --build
```

Services started:
- `postgres` (`5432`) — PostgreSQL 16 (initializes `001_init.sql`; API startup runs all sorted migrations including `002_product_v2.sql`)
- `redis` (`6379`) — Redis 7
- `api` (`8000`) — FastAPI backend
- `worker` — Dedicated `python -m app.worker` container
- `frontend` (`3000`) — Next.js standalone build proxying to `http://api:8000`

### Running Verification Checks

```bash
# Backend: 21 offline deterministic tests (mocked via respx)
cd backend
pytest -v

# Frontend: lint, TypeScript check, and production build
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## 3. Full $0/month Production Deployment

### Step 1 — Neon Postgres (Database)
1. Create a free account at [neon.tech](https://neon.tech) and create a new project (choose a region close to your backend host).
2. Copy **both** connection strings from the dashboard:
   - **Pooled** connection string (`-pooler` hostname) → `DATABASE_URL`
   - **Direct** (unpooled) connection string → `DATABASE_URL_UNPOOLED`
3. You do not need to run SQL manually — FastAPI runs all migrations in `backend/migrations/` (`001_init.sql`, `002_product_v2.sql`) idempotently on startup using `DATABASE_URL_UNPOOLED`.

### Step 2 — Upstash Redis (Locks, Cache & Circuit Breakers)
1. Create a free Redis database at [upstash.com](https://upstash.com).
2. Copy the **TCP TLS** URL (starts with `rediss://`, **not** the REST `https://` URL) → `REDIS_URL`.

### Step 3 — Google Cloud Console (Gmail API, OAuth & Pub/Sub)
1. Create a project in [Google Cloud Console](https://console.cloud.google.com).
2. Enable **Gmail API** and **Cloud Pub/Sub API**.
3. Configure **Google Auth Platform / OAuth Consent Screen**:
   - **Audience / User Type:** External
   - **Branding:** Add App Name (`MailSquish`), Support Email, Homepage URL (`https://your-app.vercel.app`), Privacy Policy URL (`https://your-app.vercel.app/privacy`), and Authorized Domain (`your-app.vercel.app` — hostname only, no `https://`).
   - **Data Access / Scopes:** `openid`, `email`, `profile`, `https://www.googleapis.com/auth/gmail.modify` (never request delete scopes).
   - **Publishing Status:** Click **Publish app** (**In Production**).
     > **Important:** Keeping the app in *Testing* causes Google refresh tokens to expire every 7 days. *In Production* (unverified) supports up to **100 lifetime users** without expiring refresh tokens — users simply click **Advanced → Go to MailSquish** on the one-time notice.
4. Create an **OAuth 2.0 Client ID** (Application type: **Web application**):
   - **Authorized JavaScript origins:**
     - `https://your-app.vercel.app`
     - `http://localhost:3000`
   - **Authorized redirect URIs:**
     - `https://your-app.vercel.app/auth/google/callback` *(recommended when using Vercel reverse-proxy rewrites)*
     - `https://your-backend.onrender.com/auth/google/callback` *(only if calling backend directly without proxy)*
     - `http://localhost:8000/auth/google/callback` *(local OAuth testing)*
   - Copy **Client ID** → `GOOGLE_CLIENT_ID` and **Client Secret** → `GOOGLE_CLIENT_SECRET`.
5. Create a **Cloud Pub/Sub Topic** (e.g., `mailsquish-gmail`):
   - Set `GOOGLE_PUBSUB_TOPIC=projects/<YOUR_PROJECT_ID>/topics/mailsquish-gmail`.
   - Open the topic's **Permissions** panel and grant principal `gmail-api-push@system.gserviceaccount.com` the role **Pub/Sub Publisher**.
6. Create a **Pub/Sub Push Subscription** on that topic:
   - **Delivery type:** **Push**
   - **Endpoint URL:** `https://your-backend.onrender.com/webhooks/gmail`
   - **Enable authentication (OIDC):** Checked
     - Select a service account email → `GOOGLE_PUBSUB_SERVICE_ACCOUNT`
     - Audience → `https://your-backend.onrender.com/webhooks/gmail` → `GOOGLE_PUBSUB_AUDIENCE`
   - **Enable payload wrapping:** Checked (standard Gmail push wrapper `{ "message": { "data": "..." } }`).

### Step 4 — Free Cloud LLM API Keys
Configure at least one provider (all three recommended for automatic failover):
1. **Groq (Primary):** [console.groq.com](https://console.groq.com) → API Keys → `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`.
2. **Google Gemini (Fallback 1):** [aistudio.google.com](https://aistudio.google.com) → Get API key → `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`.
3. **Cloudflare Workers AI (Fallback 2):** [dash.cloudflare.com](https://dash.cloudflare.com) → Workers AI → copy Account ID (`CLOUDFLARE_ACCOUNT_ID`) and create an API Token with Workers AI Read/Run permission (`CLOUDFLARE_API_TOKEN`), `CF_MODEL=@cf/meta/llama-3.2-3b-instruct`.

### Step 5 — Telegram Bot & Webhook
1. Open [@BotFather](https://t.me/BotFather) on Telegram → `/newbot` → copy token → `TELEGRAM_BOT_TOKEN` and username (without `@`) → `TELEGRAM_BOT_USERNAME`.
2. Generate a random secret for `TELEGRAM_WEBHOOK_SECRET`:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
3. Register your webhook (replace placeholders with your values):
   ```bash
   curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
     -H "Content-Type: application/json" \
     -d '{
       "url": "https://your-backend.onrender.com/webhooks/telegram",
       "secret_token": "<TELEGRAM_WEBHOOK_SECRET>"
     }'
   ```
4. Users can then connect in one click from **Settings → Telegram Alerts → Link Telegram**.

### Step 6 — Backend Deployment (Render Free Docker Web Service)
1. Generate your two required production secrets:
   ```bash
   # 32-byte AES-256-GCM encryption key
   python -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"

   # Session cookie signing secret
   python -c "import secrets; print(secrets.token_urlsafe(48))"

   # Scheduled cron secret
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. On [render.com](https://render.com), create a **Web Service** connected to your GitHub repo:
   - **Root Directory:** `backend`
   - **Runtime:** `Docker` (`backend/Dockerfile` automatically binds `${PORT:-8000}`)
   - **Instance Type:** Free
3. Add all required environment variables from Section 4 below, making sure:
   - `DEMO_MODE=false`
   - `USE_IN_MEMORY_DEMO_STORE=false`
   - `RUN_EMBEDDED_WORKER=true` *(processes the durable queue inside the free web service)*
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=lax` *(use `lax` with Vercel proxy rewrites; use `none` only for direct cross-origin requests)*
   - `FRONTEND_URL=https://your-app.vercel.app`
   - `ALLOWED_ORIGINS=https://your-app.vercel.app`
   - `GOOGLE_REDIRECT_URI=https://your-app.vercel.app/auth/google/callback`
4. Deploy and confirm `https://your-backend.onrender.com/health` returns `"status": "ok"` and `"store_type": "neon_postgres_redis"`.

### Step 7 — Frontend Deployment (Vercel)
1. On [vercel.com](https://vercel.com), import your GitHub repo and set **Root Directory** to `frontend`.
2. **Recommended (First-Party Cookie Proxy):**
   - Set `BACKEND_INTERNAL_URL=https://your-backend.onrender.com`
   - Leave `NEXT_PUBLIC_API_URL` **unset/empty** so the browser sends all requests to `/auth/*` and `/api/v1/*` on the same Vercel origin (`frontend/next.config.ts` rewrites them to Render).
3. **Alternative (Direct Cross-Origin):**
   - Set `NEXT_PUBLIC_API_URL=https://your-backend.onrender.com`, leave `BACKEND_INTERNAL_URL` empty, and set `COOKIE_SAMESITE=none` + `COOKIE_SECURE=true` on Render.
4. Deploy and verify `https://your-app.vercel.app` loads the **Sign in with Google** screen.

### Step 8 — GitHub Actions Scheduled Crons
Add these repository secrets under **GitHub Repo → Settings → Secrets and variables → Actions**:
- `CRON_SECRET` — exact match to Render's `CRON_SECRET`
- `APP_URL` — your backend URL (e.g., `https://your-backend.onrender.com`; used by `daily-digest.yml`, defaults to `https://mailsquish.onrender.com` if unset)

Two workflows run automatically:
- **`.github/workflows/renew-watches.yml`** — daily at `03:17 UTC` (wakes Render, renews Gmail watches expiring within 48 hours).
- **`.github/workflows/daily-digest.yml`** — hourly at `:00` (wakes Render, sends each user's **Daily Brief** when their local hour matches `digest_hour`).

Trigger both once manually from the **Actions** tab (`workflow_dispatch`) to verify HTTP `200`.

---

## 4. Environment Variable Reference

Every variable read by `backend/app/config.py` and `frontend/`:

| Variable | Required in Prod? | Default | Example | Description |
| --- | :---: | --- | --- | --- |
| `APP_ENV` | No | `development` | `production` | Runtime environment label. |
| `DEMO_MODE` | Yes | `true` | `false` | Enables demo login, in-memory fallbacks, and heuristic classifier only when `true`. |
| `LOG_LEVEL` | No | `INFO` | `INFO` | Python logging level. |
| `FRONTEND_URL` | Yes | `http://localhost:3000` | `https://your-app.vercel.app` | Redirect target after Google OAuth callback. |
| `ALLOWED_ORIGINS` | Yes | `http://localhost:3000` | `https://your-app.vercel.app` | Comma-separated explicit CORS allowlist (`*` is ignored). |
| `SESSION_SECRET` | Yes | *(ephemeral in demo)* | `<48-byte urlsafe>` | HS256 signing key for `mailsquish_session` cookies. |
| `COOKIE_SECURE` | Yes | `false` | `true` | Marks session & OAuth state cookies `Secure` (HTTPS only). |
| `COOKIE_SAMESITE` | Yes | `lax` | `lax` | `lax` (with Vercel proxy) or `none` (cross-origin direct). |
| `DATABASE_URL` | Yes | `postgresql://.../mailsquish` | `postgresql://...-pooler.../neondb?sslmode=require` | Pooled Postgres DSN (`statement_cache_size=0` applied automatically on `-pooler`). |
| `DATABASE_URL_UNPOOLED` | Recommended | `""` | `postgresql://.../neondb?sslmode=require` | Direct Postgres DSN used for sorted DDL migrations. |
| `NEON_BRANCH` | No | `""` | `production` | Optional metadata surfaced in `/health`. |
| `NEON_BRANCH_ID` | No | `""` | `br-xxx` | Optional Neon branch identifier. |
| `REDIS_URL` | Yes | `redis://localhost:6379/0` | `rediss://default:<pwd>@<host>:6379` | Redis TCP TLS URL for locks, rule cache, Telegram tokens, and circuit breakers. |
| `USE_IN_MEMORY_DEMO_STORE` | No | `false` | `false` | Uses in-memory store for zero-infra local testing / pytest. |
| `TOKEN_ENCRYPTION_KEY` | Yes | *(ephemeral in demo)* | `<32-byte base64>` | AES-256-GCM key encrypting `users.oauth_token_enc`. |
| `CRON_SECRET` | Yes | `""` | `<32-byte urlsafe>` | Shared secret checked via `X-Cron-Secret` on `/internal/cron/*`. |
| `GOOGLE_CLIENT_ID` | Yes | `""` | `<id>.apps.googleusercontent.com` | Google OAuth 2.0 Web Client ID. |
| `GOOGLE_CLIENT_SECRET` | Yes | `""` | `<secret>` | Google OAuth 2.0 Web Client Secret. |
| `GOOGLE_REDIRECT_URI` | Yes | `http://localhost:8000/auth/google/callback` | `https://your-app.vercel.app/auth/google/callback` | Exact callback URI registered in Google Cloud Console. |
| `GOOGLE_PUBSUB_TOPIC` | Yes | `""` | `projects/<proj>/topics/mailsquish-gmail` | Pub/Sub topic passed to Gmail `users.watch`. |
| `GOOGLE_PUBSUB_AUDIENCE` | Yes | `""` | `https://your-backend.onrender.com/webhooks/gmail` | Expected `aud` claim on Pub/Sub OIDC JWTs. |
| `GOOGLE_PUBSUB_SERVICE_ACCOUNT` | Yes | `""` | `<sa>@<proj>.iam.gserviceaccount.com` | Expected `email` claim on Pub/Sub OIDC JWTs. |
| `LLM_TIMEOUT_SECONDS` | No | `12.0` | `12` | Per-provider HTTP timeout. |
| `CIRCUIT_BREAKER_OPEN_SECONDS` | No | `60` | `60` | Default cooldown duration when a circuit trips `OPEN`. |
| `CIRCUIT_BREAKER_FAILURE_THRESHOLD` | No | `3` | `3` | Consecutive `5xx`/timeouts before tripping `OPEN`. |
| `GROQ_API_KEY` | Recommended | `""` | `<key>` | Groq API key (Provider 1). |
| `GROQ_BASE_URL` | No | `https://api.groq.com/openai/v1` | `https://api.groq.com/openai/v1` | Groq OpenAI-compatible base URL. |
| `GROQ_MODEL` | With Groq | `""` | `openai/gpt-oss-20b` | Model ID (never hardcoded in source). |
| `GEMINI_API_KEY` | Recommended | `""` | `<key>` | Google Gemini API key (Provider 2). |
| `GEMINI_BASE_URL` | No | `https://generativelanguage.googleapis.com/v1beta` | `https://generativelanguage.googleapis.com/v1beta` | Gemini API base URL. |
| `GEMINI_MODEL` | With Gemini | `""` | `gemini-3.5-flash-lite` | Model ID (never hardcoded in source). |
| `CLOUDFLARE_ACCOUNT_ID` | Optional | `""` | `<account-id>` | Cloudflare account ID (Provider 3). |
| `CLOUDFLARE_API_TOKEN` | Optional | `""` | `<token>` | Cloudflare Workers AI token (Provider 3). |
| `CLOUDFLARE_BASE_URL` | No | `https://api.cloudflare.com/client/v4` | `https://api.cloudflare.com/client/v4` | Cloudflare API base URL. |
| `CF_MODEL` | With CF | `""` | `@cf/meta/llama-3.2-3b-instruct` | Model ID (never hardcoded in source). |
| `TELEGRAM_BOT_TOKEN` | Optional | `""` | `<bot-token>` | Telegram Bot API token from `@BotFather`. |
| `TELEGRAM_BOT_USERNAME` | Optional | `""` | `your_mailsquish_bot` | Cached bot username for 1-click deep-links (auto-fetched via `getMe` if blank). |
| `TELEGRAM_WEBHOOK_SECRET` | Optional | `""` | `<secret>` | Checked against `X-Telegram-Bot-Api-Secret-Token`. |
| `TELEGRAM_DEFAULT_CHAT_ID` | Optional | `""` | `<chat-id>` | Optional fallback chat ID. |
| `RUN_EMBEDDED_WORKER` | Render Free | `false` | `true` | Runs the async worker loop inside the FastAPI process. |
| `WORKER_CONCURRENCY` | No | `4` | `4` | Concurrent worker tasks in standalone `python -m app.worker`. |
| `WORKER_POLL_INTERVAL_SECONDS` | No | `0.25` | `0.25` | Poll sleep interval when queue is empty. |
| `WORKER_MAX_ATTEMPTS` | No | `5` | `5` | Attempts before routing a job to `dlq`. |
| `CLASSIFICATION_ARCHIVE_THRESHOLD` | No | `0.80` | `0.80` | Minimum confidence required to clean `useless` mail (lower → `uncertain`). |
| `BACKEND_INTERNAL_URL` *(Frontend)* | Recommended | `""` | `https://your-backend.onrender.com` | Server-side Next.js rewrite target enabling first-party `SameSite=Lax` cookies. |
| `NEXT_PUBLIC_API_URL` *(Frontend)* | Direct only | `""` | `http://localhost:8000` | Leave empty on Vercel when using `BACKEND_INTERNAL_URL`. |

---

## 5. Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| **`redirect_uri_mismatch` on Google login** | `GOOGLE_REDIRECT_URI` doesn't exactly match Google Cloud Console's Authorized Redirect URIs. | Ensure scheme, host, and path match character-for-character (e.g., `https://your-app.vercel.app/auth/google/callback`). |
| **`401 Unauthorized` immediately after login** | Cross-origin cookie blocked because `NEXT_PUBLIC_API_URL` points directly to Render with `COOKIE_SAMESITE=lax`. | Prefer `BACKEND_INTERNAL_URL` on Vercel with `NEXT_PUBLIC_API_URL` empty and `COOKIE_SAMESITE=lax`. |
| **`Invalid or missing OAuth state` (`400`)** | Callback hit a different origin than `/auth/google` (so `oauth_state` cookie wasn't sent). | Start and finish OAuth on the exact same host (Vercel proxy or Render directly). |
| **Google shows "This app isn't verified"** | Expected for External Production apps under 100 users without a CASA audit. | Click **Advanced → Go to MailSquish** to proceed safely. |
| **No real Gmail push arriving** | Gmail API disabled, missing `gmail-api-push@system.gserviceaccount.com` Publisher role, or subscription set to *Pull* instead of *Push*. | Re-check Step 3.5 & 3.6 and verify subscription delivery type is **Push** with payload wrapping enabled. |
| **GitHub cron fails with HTTP error on first attempt** | Render Free instance was sleeping. | Both workflows already retry `/health` 10×10s; re-run the workflow if Render took >100s to wake. |
| **`Redis unavailable` on startup** | Upstash REST URL (`https://...`) used instead of TCP TLS URL (`rediss://...`). | Copy the `rediss://` connection string from Upstash. |
| **`ZoneInfoNotFoundError` on Windows** | OS lacks system IANA tzdata files. | Run `pip install tzdata` (already included in `backend/requirements.txt`). |
