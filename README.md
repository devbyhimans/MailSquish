<div align="center">

  <a href="https://mail-squish.vercel.app">
    <img src="docs/assets/banner.svg" alt="MailSquish — Quiet your inbox. Never miss what matters." width="100%" />
  </a>

  <br />
  <br />

  <p>
    <a href="https://mail-squish.vercel.app"><img src="https://img.shields.io/badge/Live_App-mail--squish.vercel.app-6366F1?style=flat-square&labelColor=111114" alt="Live App" /></a>
    <img src="https://img.shields.io/badge/Python-3.12%2B-18181B?style=flat-square&logo=python&logoColor=FAFAFA&labelColor=111114" alt="Python 3.12+" />
    <img src="https://img.shields.io/badge/FastAPI-0.115%2B-18181B?style=flat-square&logo=fastapi&logoColor=10B981&labelColor=111114" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Next.js-15.5-18181B?style=flat-square&logo=nextdotjs&logoColor=FAFAFA&labelColor=111114" alt="Next.js 15" />
    <img src="https://img.shields.io/badge/PostgreSQL-16-18181B?style=flat-square&logo=postgresql&logoColor=818CF8&labelColor=111114" alt="PostgreSQL 16" />
    <img src="https://img.shields.io/badge/Redis-7-18181B?style=flat-square&logo=redis&logoColor=F43F5E&labelColor=111114" alt="Redis 7" />
    <img src="https://img.shields.io/badge/Tests-21_passing-10B981?style=flat-square&labelColor=111114" alt="Tests: 21 passing" />
  </p>

  <p>
    <a href="https://mail-squish.vercel.app"><strong>Live App</strong></a> ·
    <a href="#features">Features</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#quick-start">Quick Start</a> ·
    <a href="docs/ARCHITECTURE.md">System Design</a> ·
    <a href="docs/SETUP_GUIDE.md">Self-Hosting</a> ·
    <a href="docs/SECURITY_AND_PRIVACY.md">Security</a>
  </p>

</div>

---

## Why MailSquish?

Traditional Gmail filters break the moment a sender changes templates. Polling scripts waste API quotas, and naive AI bots either spam your phone with every notification or risk deleting something important.

**MailSquish** takes a push-driven approach: Gmail notifies it instantly when mail arrives, a deterministic filter handles obvious noise at zero LLM cost, a circuit-breaking multi-provider AI router summarizes the rest with plain-English bullets, and urgent messages reach Telegram right away — **without ever deleting a single email**.

---

## Features

| Capability | What It Does |
| --- | --- |
| **4-Tier People & Companies Priorities** | Set exact email or `@domain` rules with optional friendly notes (e.g., *My Manager*, *HR*): **Super Important** (instant alert, breaks Quiet Hours), **Keep in Inbox**, **Daily Summary**, or **Always Skip**. |
| **Multi-Domain Work & College Intelligence** | Add multiple work or college domains (comma-separated, up to 15). Direct `To:` emails from colleagues stay **Important**, while `Cc:`-only threads and `noreply@` / `notifications@` bots route quietly into **Updates**. |
| **Thread-Aware Actionable AI Summaries** | Strips quoted reply chains (`gmail_quote`, `blockquote`, `>`, `On ... wrote:`) before summarizing so you read the newest update as 1–2 concise bullets with an **Action Needed** pill (`Reply requested`, `Deadline`, `Check account`). |
| **Safe Mode & Auto-Clean** | **Safe Mode is on by default:** low-priority mail only receives the `MailSquish/Cleaned` label and stays in your Inbox until you turn on Auto-Clean. `messages.delete` is never called anywhere in the codebase. |
| **Daily Brief & Quiet Hours** | Timezone-aware consolidated Telegram **Daily Brief** with your Updates and Cleaned count, plus **Quiet Hours** (midnight wrap-around supported) where only **Super Important** senders break through. |
| **Read-Only Preview & One-Click Pause** | Click **Preview my last 5 emails** to dry-run triage with zero Gmail or database changes, or pause sorting for 1 hour, until tomorrow morning (8 AM), or indefinitely. |

---

## Product Screenshots

<details open>
  <summary><strong>Preview Interface & Telegram Briefs</strong> (click to toggle)</summary>
  <br />
  <table>
    <tr>
      <th width="42%">Home & Safe Mode</th>
      <th width="42%">Priorities & Multi-Domain Rules</th>
      <th width="16%">Telegram Brief</th>
    </tr>
    <tr>
      <td align="center">
        <img src="docs/assets/screenshot-home.png" alt="MailSquish Home View" width="100%" />
      </td>
      <td align="center">
        <img src="docs/assets/screenshot-priorities.png" alt="MailSquish Priorities View" width="100%" />
      </td>
      <td align="center">
        <img src="docs/assets/screenshot-telegram.png" alt="MailSquish Telegram Daily Brief" width="100%" />
      </td>
    </tr>
  </table>
  <p align="center">
    <sub>Drop real redacted captures into <code>docs/assets/</code> — see <a href="docs/assets/README.md">docs/assets/README.md</a> for recommended dimensions.</sub>
  </p>
</details>

---

## Architecture

Built with 1M-user distributed systems patterns engineered to run at **$0/month** on free tiers (Vercel, Render Free, Neon Postgres, Upstash Redis, and free-tier LLM APIs).

```mermaid
flowchart LR
    GMAIL["Gmail Inbox"] -->|"Push Notification"| PUBSUB["Google Cloud Pub/Sub"]
    PUBSUB -->|"OIDC JWT POST"| API["FastAPI Ingestion API"]
    BROWSER["User Browser"] -->|"First-Party Cookies"| VERCEL["Next.js 15 on Vercel"]
    VERCEL -->|"Reverse Proxy /auth & /api/v1"| API

    API -->|"Sync Lock & Cache"| REDIS["Upstash Redis"]
    API -->|"ON CONFLICT DO NOTHING"| PG["Neon Postgres Queue"]
    PG -->|"FOR UPDATE SKIP LOCKED"| WORKER["Async Triage Worker"]
    REDIS -->|"Rules & Circuit State"| WORKER

    WORKER -->|"Stage 2 Fallback"| ROUTER["LLM Router: Groq -> Gemini -> Cloudflare"]
    WORKER -->|"messages.modify Only"| GMAIL
    WORKER -->|"Instant Alert / Defer"| TG["Telegram Bot"]

    CRON["GitHub Actions Crons"] -->|"Daily Watch & Hourly Brief"| API
```

> Full sequence diagrams, triage waterfall, circuit breaker state machine, ERD, failure-mode matrix, and 1M-user scaling blueprint live in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## Engineering Highlights

| Pattern | Implementation | Why It Matters |
| --- | --- | --- |
| **Push-Over-Poll Ingestion** | Gmail `users.watch` → Pub/Sub OIDC webhook → `history.list` with automatic HTTP `404` cursor recovery | Sub-second reaction time with minimal Gmail API quota usage |
| **ACID Durable Job Queue** | Postgres `email_jobs` with `UNIQUE (user_id, gmail_message_id)`, partial pending index, and `FOR UPDATE SKIP LOCKED` | Zero duplicate processing across concurrent workers with no Kafka/RabbitMQ ops cost |
| **Two-Stage Zero-Cost Filtering** | Redis-cached 4-tier rules, work/college domain check, and RFC bulk headers resolve before any LLM call | Saves LLM tokens and resolves routine mail in milliseconds |
| **3-Provider Circuit Breaker** | Groq → Gemini → Cloudflare Workers AI with Redis `CLOSED` / `OPEN` / `HALF_OPEN` state, `Retry-After` honoring, exponential backoff + jitter, and DLQ | Stays resilient through free-tier `429` rate limits and transient outages |
| **Prompt-Injection Defense** | BeautifulSoup HTML/script/hidden-CSS stripping, quoted-thread removal, `<untrusted_email>` XML delimiting, strict Pydantic JSON validation, zero tool-calling access | Malicious emails cannot hijack classification or trigger inbox actions |
| **Security & Multi-Tenancy** | AES-256-GCM encrypted OAuth tokens (`BYTEA`), CSRF `oauth_state`, HS256 signed `HttpOnly` cookies, strict CORS, and `WHERE user_id = $1` scoping on every query | Zero plaintext credentials at rest and strict tenant isolation |
| **Verified Quality** | `21` deterministic offline `pytest` scenarios (mocked with `respx`) + Next.js `15.5.31` main route `/` at `15.5 kB` (`162 kB` First Load JS) | Fast, reliable deploys with zero regressions |

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | Next.js `15.5` (App Router, TypeScript), Tailwind CSS, Motion (`motion/react`), Lucide Icons, `Geist` & `Geist_Mono` |
| **Backend API & Worker** | Python `3.12+`, FastAPI, `asyncio`, `asyncpg`, `httpx`, `beautifulsoup4`, `pydantic-settings`, `tzdata` |
| **Data & Queue** | PostgreSQL `16` (Neon serverless pooled + direct), Redis `7` (Upstash TLS) |
| **LLM Failover Router** | Groq (`openai/gpt-oss-20b`) → Google Gemini (`gemini-3.5-flash-lite`) → Cloudflare Workers AI (`@cf/meta/llama-3.2-3b-instruct`) |
| **Notifications & Feedback** | Telegram Bot API (instant alerts, inline feedback buttons, hourly timezone-aware Daily Brief) |
| **Auth & Security** | Google OAuth 2.0 (`gmail.modify`), `cryptography` (AES-256-GCM), `PyJWT` (HS256 `HttpOnly` cookies), Google Pub/Sub OIDC JWT |
| **Hosting & Automation** | Vercel (frontend + first-party rewrite proxy), Render (Docker FastAPI + embedded worker), GitHub Actions (watch renewal + Daily Brief crons) |

---

## Quick Start

Run the full app locally in `DEMO_MODE=true` with **zero external API keys required**.

```bash
# 1. Clone and create your local env file
git clone https://github.com/devbyhimans/MailSquish.git
cd MailSquish
cp .env.example .env.local
```

```bash
# 2. Backend (FastAPI + in-memory demo store + embedded worker)
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
DEMO_MODE=true USE_IN_MEMORY_DEMO_STORE=true RUN_EMBEDDED_WORKER=true uvicorn app.main:app --reload --port 8000
```

```bash
# 3. Frontend (in a second terminal)
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` and click **Try interactive demo**.

```bash
# 4. Run the 21-test offline verification suite
cd backend
pytest -v
```

> Ready for real Gmail push triage, Neon, Upstash, Telegram, Render, and Vercel at **$0/month**? Follow the step-by-step **[docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)**.

---

## Documentation Index

| Document | Contents |
| --- | --- |
| **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** | System design, 5 Mermaid diagrams, trade-offs, failure modes, and 1M-user scaling blueprint |
| **[docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)** | Local dev, Docker Compose, full $0 production deployment, complete env var matrix, and troubleshooting |
| **[docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md)** | Zero-deletion invariant, AES-256-GCM envelope format, cookie auth, multi-tenancy, and prompt-injection defense |
| **[docs/API_REFERENCE.md](docs/API_REFERENCE.md)** | Complete FastAPI endpoint reference verified directly against `backend/app/main.py` |
| **[infra/DEPLOYMENT.md](infra/DEPLOYMENT.md)** | Quick deployment checklist (points to `docs/SETUP_GUIDE.md` as source of truth) |
