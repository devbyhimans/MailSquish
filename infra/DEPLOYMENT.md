# MailSquish — Deployment Guide (Render + Vercel + Neon + Upstash)

> **Note:** For the complete, up-to-date local and $0 production deployment guide (including Product V2 crons, troubleshooting, and full env var reference), see **[docs/SETUP_GUIDE.md](../docs/SETUP_GUIDE.md)**.

## 1. Architecture
- **Frontend (Vercel)**: `/frontend` — Next.js 15.5 (Obsidian Precision UI). Uses FastAPI Google OAuth `HttpOnly` session cookies (`credentials: "include"`).
- **Backend API (Render)**: `/backend` — FastAPI Docker Web Service (`mailsquish-api`). Handles Google OAuth (`/auth/google`, `/auth/google/callback`, `/auth/me`, `/auth/logout`), Gmail API, Pub/Sub webhook, LLM router, and Telegram webhooks.
- **Database (Neon)**: External Serverless Postgres (`DATABASE_URL` pooled with `statement_cache_size=0`, `DATABASE_URL_UNPOOLED` for DDL migrations).
- **Cache / Locks / Circuit Breakers (Upstash)**: External Redis (`rediss://...`).
- **Google Cloud (Config Only)**: OAuth 2.0 Web Client, Gmail API, Pub/Sub topic & push subscription, IAM service account.

---

## 2. Backend Environment Variables (Render — `mailsquish-api`)
Copy values from your local `.env.local` (never commit secrets):
- `APP_ENV=production`
- `DEMO_MODE=false`
- `USE_IN_MEMORY_DEMO_STORE=false`
- `FRONTEND_URL=https://mail-squish.vercel.app`
- `ALLOWED_ORIGINS=https://mail-squish.vercel.app`
- `SESSION_SECRET=<generate with python -c "import secrets; print(secrets.token_urlsafe(48))">`
- `COOKIE_SECURE=true`
- `COOKIE_SAMESITE=lax` *(use `lax` when Vercel reverse-proxies via `BACKEND_INTERNAL_URL`; use `none` only if calling Render cross-origin directly)*
- `DATABASE_URL`, `DATABASE_URL_UNPOOLED`
- `REDIS_URL` (`rediss://...`)
- `TOKEN_ENCRYPTION_KEY`, `CRON_SECRET`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI=https://mailsquish.onrender.com/auth/google/callback` *(or `https://mail-squish.vercel.app/auth/google/callback` if using Vercel reverse proxy)*
- `GOOGLE_PUBSUB_TOPIC`, `GOOGLE_PUBSUB_AUDIENCE`, `GOOGLE_PUBSUB_SERVICE_ACCOUNT`
- `GROQ_API_KEY`, `GROQ_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CF_MODEL`
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_DEFAULT_CHAT_ID` *(optional until Telegram is wired)*

---

## 3. Frontend Environment Variables (Vercel — `mail-squish`)
Set **Root Directory** to `frontend`.

**Recommended (First-Party `SameSite=Lax` Cookies via Next.js Rewrite Proxy):**
- `BACKEND_INTERNAL_URL=https://mailsquish.onrender.com`
- Leave `NEXT_PUBLIC_API_URL` **empty/unset** so browser calls `/auth/*` and `/api/v1/*` on the same Vercel origin.

**Direct Cross-Origin Alternative:**
- `NEXT_PUBLIC_API_URL=https://mailsquish.onrender.com`
- Set `COOKIE_SAMESITE=none` and `COOKIE_SECURE=true` on Render.

*(Any old `NEON_AUTH_*` vars can be safely removed from both Vercel and Render.)*

---

## 4. Google Cloud Console Checklist
1. Enable **Gmail API** and **Cloud Pub/Sub API**.
2. Set OAuth Consent Screen to **In Production** (unverified mode supports up to 100 users and avoids the 7-day Testing refresh-token expiry).
   - Scopes: `openid`, `email`, `profile`, `https://www.googleapis.com/auth/gmail.modify` (never delete scopes).
3. Add your callback URI to **Authorized Redirect URIs**:
   - `https://mailsquish.onrender.com/auth/google/callback` (direct)
   - and/or `https://mail-squish.vercel.app/auth/google/callback` (if using Vercel proxy)
4. Grant `gmail-api-push@system.gserviceaccount.com` the **Pub/Sub Publisher** role on your topic.
5. Point Pub/Sub push subscription to `https://mailsquish.onrender.com/webhooks/gmail` with OIDC auth enabled.

---

## 5. Local Docker Run (`DEMO_MODE=true`)
```bash
cd infra
docker compose up --build
```
Open `http://localhost:3000` and click **Enter Local Demo** (or configure Google OAuth locally with `http://localhost:8000/auth/google/callback`).
