# MailSquish — Deployment Guide ($0 Free-Tier Stack)

## 1. Local Full-Stack Run (`DEMO_MODE=true`)

From `/infra`:
```bash
docker compose up --build
```
Services started:
- **Postgres 16** — `localhost:5432` (auto-applies `backend/migrations/001_init.sql`)
- **Redis 7** — `localhost:6379` (sync locks, `sender_rules` cache, LLM circuit breakers)
- **FastAPI Backend** — `http://localhost:8000` (`/docs` for OpenAPI, `/api/simulate-email` for sandbox)
- **Async Worker Pool** — `python -m app.worker` (`FOR UPDATE SKIP LOCKED`)
- **Next.js Dashboard** — `http://localhost:3000`

### Running Without Docker (Demo Sandbox)
```powershell
# Backend (from /backend)
$env:DEMO_MODE="true"
$env:USE_IN_MEMORY_DEMO_STORE="true"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Frontend (from /frontend)
npm run dev
```

---

## 2. Free-Tier Production Stack (<50 Real Users at $0/mo)

| Layer | Provider | Free Tier |
|---|---|---|
| PostgreSQL | **Neon** | 0.5 GB storage, serverless Postgres |
| Redis | **Upstash** | 10k commands/day serverless Redis |
| Backend API + Worker | **Google Cloud Run** or **Render** | Generous free requests / free web service |
| Frontend Dashboard | **Vercel** | Unlimited hobby deploys |

### Backend Environment Variables
Copy `.env.example` and configure:
- `DEMO_MODE=false`
- `USE_IN_MEMORY_DEMO_STORE=false`
- `DATABASE_URL` → Neon connection string (`sslmode=require`)
- `REDIS_URL` → Upstash `rediss://` URL
- `TOKEN_ENCRYPTION_KEY` → Generate 32-byte key:
  ```bash
  python -c "import os,base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
  ```
- `CRON_SECRET` → Random secret for `POST /internal/cron/renew-watches`
- `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-20b`
- `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CF_MODEL=@cf/meta/llama-3.2-3b-instruct`
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`
- `ALLOWED_ORIGINS` → Your Vercel frontend URL

### Deploy Backend on Cloud Run
```bash
gcloud run deploy mailsquish-api \
  --source ./backend \
  --region us-central1 \
  --allow-unauthenticated
```
For the worker process, deploy a second service/job running `python -m app.worker` (same image & env vars).

### Deploy Frontend on Vercel
1. Import repo in Vercel and set **Root Directory** to `frontend`.
2. Set `NEXT_PUBLIC_API_URL` to your Cloud Run / Render backend URL.
3. Deploy (uses `frontend/vercel.json`).

---

## 3. Google Cloud Console Checklist

1. **Create GCP Project** and enable:
   - **Gmail API**
   - **Cloud Pub/Sub API**
2. **OAuth Consent Screen (CRITICAL)**:
   - Configure scopes: `gmail.modify` (do **NOT** request `gmail.full` / delete scopes), `openid`, `email`, `profile`.
   - Set publishing status to **In Production** (unverified mode supports up to **100 users**).
   - Why? Leaving the app in *Testing* mode causes Google OAuth refresh tokens to expire every **7 days**.
3. **Create OAuth 2.0 Web Client**:
   - Add authorized redirect URI matching `GOOGLE_REDIRECT_URI`.
4. **Create Pub/Sub Topic & Push Subscription**:
   - Topic: `projects/<PROJECT_ID>/topics/mailsquish-gmail`
   - Grant `gmail-api-push@system.gserviceaccount.com` the **Pub/Sub Publisher** role on the topic.
   - Create a Push Subscription pointing to `https://<BACKEND_URL>/webhooks/gmail`.
   - Enable **Authentication** (OIDC token) using your push service account (`GOOGLE_PUBSUB_SERVICE_ACCOUNT`) and audience (`GOOGLE_PUBSUB_AUDIENCE`).
5. **Schedule Watch Renewal Cron (Every 24h)**:
   - Use Cloud Scheduler or GitHub Actions cron to call:
     ```bash
     curl -X POST https://<BACKEND_URL>/internal/cron/renew-watches \
       -H "X-Cron-Secret: $CRON_SECRET"
     ```

---

## 4. Wire Telegram Bot Webhook

1. Create a bot via `@BotFather` and copy `TELEGRAM_BOT_TOKEN`.
2. Register the webhook with secret header verification:
   ```bash
   curl -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
     -H "Content-Type: application/json" \
     -d '{
       "url": "https://<BACKEND_URL>/webhooks/telegram",
       "secret_token": "'"${TELEGRAM_WEBHOOK_SECRET}"'"
     }'
   ```
3. Every `urgent` and `interesting` alert includes inline feedback buttons:
   - `fb:vip:{msg_id}` → Upserts VIP rule + clears Redis cache
   - `fb:mute:{msg_id}` → Upserts Mute rule + clears Redis cache
   - `fb:wrong:{msg_id}` → Flags `processed_emails.user_override` + clears Redis cache
