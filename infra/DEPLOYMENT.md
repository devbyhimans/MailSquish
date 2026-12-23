# MailSquish — Deployment Guide (Render + Vercel + Neon + Upstash)

> **Note:** For the complete local, CI, eval, troubleshooting, and env var guide, see **[docs/SETUP_GUIDE.md](../docs/SETUP_GUIDE.md)**.

## 1. Architecture
- **Frontend (Vercel):** `/frontend` — Next.js `15.5.31` (Obsidian / Porcelain Precision UI, dark default). Uses FastAPI Google OAuth `HttpOnly` session cookies (`credentials: "include"`).
- **Backend API (Render):** `/backend` — FastAPI Docker Web Service (`mailsquish-api`, `RUN_EMBEDDED_WORKER=true`). Handles modular routers (`/auth/*`, `/webhooks/*`, `/internal/cron/*`, `/api/*`), local RS256 Pub/Sub JWKS verification, 3-provider LLM router, and embedded event-driven `TriageWorker`.
- **Database (Neon):** External Serverless Postgres (`DATABASE_URL` pooled with `statement_cache_size=0`, `DATABASE_URL_UNPOOLED` for advisory-locked migrations `001`–`003` tracked in `schema_migrations`).
- **Cache / Locks / Rate Limits / Circuit Breakers (Upstash):** External Redis (`rediss://...`).
- **Google Cloud (Config Only):** OAuth 2.0 Web Client, Gmail API, Pub/Sub topic & push subscription, IAM service account.
- **Automation (GitHub Actions):** `.github/workflows/ci.yml` (Postgres 16 + Redis 7 tests + frontend CI), `renew-watches.yml` (daily `03:17 UTC`), and `daily-digest.yml` (hourly `:00`).

---

## 2. Backend Environment Variables (Render — `mailsquish-api`)
Copy values from your local `.env.local` (never commit secrets). When `DEMO_MODE=false`, FastAPI **fails closed at startup** if `TOKEN_ENCRYPTION_KEY`, `SESSION_SECRET`, `CRON_SECRET`, or `TELEGRAM_WEBHOOK_SECRET` (when `TELEGRAM_BOT_TOKEN` is set) is missing:
- `APP_ENV=production`
- `DEMO_MODE=false`
- `USE_IN_MEMORY_DEMO_STORE=false`
- `RUN_EMBEDDED_WORKER=true`
- `FRONTEND_URL=https://mail-squish.vercel.app`
- `ALLOWED_ORIGINS=https://mail-squish.vercel.app`
- `SESSION_SECRET=<generate with python -c "import secrets; print(secrets.token_urlsafe(48))">`
- `COOKIE_SECURE=true`
- `COOKIE_SAMESITE=lax` *(use `lax` with Vercel reverse proxy `BACKEND_INTERNAL_URL`; use `none` only if calling Render cross-origin directly)*
- `DATABASE_URL`, `DATABASE_URL_UNPOOLED`
- `REDIS_URL` (`rediss://...`)
- `TOKEN_ENCRYPTION_KEY` *(32-byte base64 key)*, `CRON_SECRET`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI=https://mail-squish.vercel.app/auth/google/callback` *(recommended with Vercel proxy; or `https://mailsquish.onrender.com/auth/google/callback` if direct)*
- `GOOGLE_PUBSUB_TOPIC`, `GOOGLE_PUBSUB_AUDIENCE`, `GOOGLE_PUBSUB_SERVICE_ACCOUNT`
- `LLM_TIMEOUT_SECONDS=25` *(recommended so Cloudflare cold starts finish cleanly)*
- `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`
- `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CF_MODEL=@cf/google/gemma-4-26b-a4b-it`
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_DEFAULT_CHAT_ID`

---

## 3. Frontend Environment Variables (Vercel — `mail-squish`)
Set **Root Directory** to `frontend`.

**Recommended (First-Party `SameSite=Lax` Cookies via Next.js Rewrite Proxy):**
- `BACKEND_INTERNAL_URL=https://mailsquish.onrender.com`
- Leave `NEXT_PUBLIC_API_URL` **empty/unset** so browser calls `/auth/*` and `/api/v1/*` on the same Vercel origin.

**Direct Cross-Origin Alternative:**
- `NEXT_PUBLIC_API_URL=https://mailsquish.onrender.com`
- Set `COOKIE_SAMESITE=none` and `COOKIE_SECURE=true` on Render.

---

## 4. Google Cloud Console Checklist
1. Enable **Gmail API** and **Cloud Pub/Sub API**.
2. Set OAuth Consent Screen to **In Production** (unverified mode supports up to 100 lifetime users and avoids the 7-day Testing refresh-token expiry).
   - Scopes: `openid`, `email`, `profile`, `https://www.googleapis.com/auth/gmail.modify` (never delete scopes).
3. Add your exact callback URI to **Authorized Redirect URIs**:
   - `https://mail-squish.vercel.app/auth/google/callback` (recommended proxy)
4. Grant `gmail-api-push@system.gserviceaccount.com` the **Pub/Sub Publisher** role on your topic.
5. Point Pub/Sub **Push** subscription to `https://mailsquish.onrender.com/webhooks/gmail` with OIDC auth and payload wrapping enabled.

---

## 5. Local Docker Run (`DEMO_MODE=true`)
```bash
cd infra
docker compose up --build
```
Open `http://localhost:3000` and click **Try interactive demo**.
