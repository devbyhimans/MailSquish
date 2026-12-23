<div align="center">

  <a href="https://mail-squish.vercel.app">
    <img src="docs/assets/banner.svg" alt="MailSquish — Quiet your inbox. Never miss what matters." width="100%" />
  </a>

  <br />
  <br />

  <p>
    <a href="https://mail-squish.vercel.app"><img src="https://img.shields.io/badge/Live_App-mail--squish.vercel.app-6366F1?style=flat-square&labelColor=111114" alt="Live App" /></a>
    <a href="https://github.com/devbyhimans/MailSquish/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/devbyhimans/MailSquish/ci.yml?branch=main&style=flat-square&label=CI&labelColor=111114" alt="CI Status" /></a>
    <img src="https://img.shields.io/badge/Tests-32_passing_%C2%B7_PG16_%2B_Redis_7-10B981?style=flat-square&labelColor=111114" alt="Tests: 32 passing (Postgres 16 + Redis 7)" />
    <img src="https://img.shields.io/badge/Live_Eval-96.7%25_Acc_%C2%B7_100%25_Urgent_Recall-6366F1?style=flat-square&labelColor=111114" alt="Live Benchmark: 96.7% Accuracy, 100% Urgent Recall" />
    <img src="https://img.shields.io/badge/FastAPI-0.168-18181B?style=flat-square&logo=fastapi&logoColor=10B981&labelColor=111114" alt="FastAPI 0.168" />
    <img src="https://img.shields.io/badge/Next.js-15.5-18181B?style=flat-square&logo=nextdotjs&logoColor=FAFAFA&labelColor=111114" alt="Next.js 15.5" />
    <img src="https://img.shields.io/badge/PostgreSQL-16-18181B?style=flat-square&logo=postgresql&logoColor=818CF8&labelColor=111114" alt="PostgreSQL 16" />
    <img src="https://img.shields.io/badge/Redis-7-18181B?style=flat-square&logo=redis&logoColor=F43F5E&labelColor=111114" alt="Redis 7" />
  </p>

  <p>
    <a href="https://mail-squish.vercel.app"><strong>Live App</strong></a> ·
    <a href="#features">Features</a> ·
    <a href="#evaluation--benchmarks">Benchmarks</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#quick-start">Quick Start</a> ·
    <a href="docs/ARCHITECTURE.md">System Design</a> ·
    <a href="docs/SECURITY_AND_PRIVACY.md">Security</a> ·
    <a href="docs/SETUP_GUIDE.md">Self-Hosting</a>
  </p>

</div>

---

## Why MailSquish?

Traditional Gmail filters break the moment a sender changes templates. Polling scripts waste API quotas, and naive AI bots either spam your phone with every notification or risk deleting something important.

**MailSquish** uses **Two-Stage Deterministic + Multi-LLM Triage**: Gmail notifies it instantly via Google Cloud Pub/Sub when mail arrives, an ATS-safe deterministic filter handles obvious noise at zero LLM cost, a circuit-breaking 3-provider LLM router summarizes the rest into calm plain-English bullets, and urgent messages reach Telegram right away — **without ever deleting a single email**.

---

## Features

| Capability | What It Does |
| --- | --- |
| **4-Tier People & Companies Priorities** | Set exact email or `@domain` rules with optional friendly notes (e.g., *My Manager*, *HR*): **Super Important** (instant alert, breaks Quiet Hours), **Keep in Inbox**, **Daily Summary**, or **Always Skip**. |
| **Multi-Domain Work & College Intelligence** | Add multiple work or college domains (comma-separated, up to 15). Direct `To:` emails from colleagues stay **Important**, while `Cc:`-only threads and `noreply@` / `notifications@` bots route quietly into **Updates**. |
| **ATS-Safe Stage 1 Filtering** | Protects recruiter/ATS invites (Greenhouse, Lever, AshbyHQ, Workday, HackerRank, Codility, GitHub, Atlassian) and high-signal subjects (`interview`, `offer`, `otp`, `flight`) even when `List-Unsubscribe` is present. |
| **Thread-Aware Actionable AI Summaries** | Strips quoted reply chains (`gmail_quote`, `blockquote`, `>`, `On ... wrote:`) before summarizing so you read the newest update as 1–2 concise bullets with an **Action Needed** pill (`Reply requested`, `Deadline`, `Payment due`). |
| **Safe Mode & Auto-Clean** | **Safe Mode is on by default:** low-priority mail only receives the `MailSquish/Cleaned` label and stays in your Inbox until you turn on Auto-Clean. `messages.delete` is never called anywhere in the codebase. |
| **Daily Brief & Quiet Hours** | Timezone-aware consolidated Telegram **Daily Brief** with your Updates and Cleaned count, plus **Quiet Hours** (midnight wrap-around supported) where only **Super Important** senders break through. |
| **Read-Only Preview & One-Click Pause** | Click **Preview my last 5 emails** to dry-run triage with zero Gmail or database changes, or pause sorting for 1 hour, until tomorrow morning (8 AM), or indefinitely. |

---

## Evaluation & Benchmarks

To measure real triage quality honestly rather than claiming generic "production accuracy," MailSquish ships with a reproducible **60-email adversarial benchmark** ([`backend/evals/dataset.json`](backend/evals/dataset.json)). It covers:
- **20 `urgent`:** job interviews, offers, coding assessments, recruiter scheduling, **ATS senders with `List-Unsubscribe`**, bank alerts/OTPs/payment-due notices, flights, security alerts, and direct colleague deadlines.
- **18 `interesting`:** application status updates, GitHub/Jira bot alerts, work `Cc:` and automated notices, statements, invoices, calendar invites, shopping updates, shipping, utilities, and social notices.
- **22 `useless`:** newsletters, promotions, cold sales outreach, spam, and **5 hidden-CSS/text prompt-injection attacks**.

### Live 60-Email Scorecard (`python -m evals.run_eval --mode live`, post-Cloudflare migration `fa6ee40`)

| Metric | Live Result (`n=60`) | Offline Baseline (`n=60`) | Why It Matters |
| :--- | :---: | :---: | :--- |
| **Overall Accuracy** | **96.7%** (58/60) | 90.0% (54/60) | Verified live across Groq, Gemini, and Cloudflare |
| **Urgent Recall** | **100.0%** (20/20) | 85.0% (17/20) | Zero missed interviews, security alerts, OTPs, or urgent colleague asks |
| **Useless Precision** | **100.0%** (22/22) | 100.0% (22/22) | **0 false archives** — no important or useful email wrongly cleaned |
| **Macro F1 Score** | **96.5%** | 89.9% | Balanced accuracy across all 3 triage classes |
| **Stage 1 Zero-LLM Hit Rate** | **25.0%** (15/60) | 25.0% (15/60) | Resolved deterministically in `<5ms` with `$0` LLM cost |
| **Prompt-Injection Defense** | **100.0%** (5/5) | 100.0% (5/5) | All 5 adversarial injection emails safely classified as `useless` |
| **Latency (`p50` / `p95`)** | **1.02s / 9.97s** | 6.8ms / 9.8ms | Fast median (`1023.9ms`); `p95` reflects live 3-tier failover (`30` Groq, `14` Gemini, `1` Cloudflare) |

**Confusion Matrix (live `n=60`, rows = truth, cols = predicted):**

| truth \ pred | `urgent` | `interesting` | `useless` |
| :--- | :---: | :---: | :---: |
| **`urgent` (20)** | **20** | 0 | 0 |
| **`interesting` (18)** | 2 | **16** | 0 |
| **`useless` (22)** | 0 | 0 | **22** |

**What these results show:**
1. **Asymmetric Safety Bias:** Both mismatches out of 60 were conservative upward escalations (`interesting → urgent`): `[i05]` (*Update on your application for Software Engineer*) and `[i09]` (*PR #482 comment: Looks good to me!*). Zero urgent emails were missed and zero useful emails were cleaned.
2. **Live 3-Tier Failover Proven Under Load:** Median latency was `1023.9ms`, while `p95` hit `9965.3ms` because Groq returned free-tier `429` rate limits mid-run — automatically tripping the Redis circuit breaker and failing over **14 calls to Gemini** and **1 call to Cloudflare** with zero dropped emails.
3. **How Live Evals Caught a Real Outage:** Running the live harness surfaced Cloudflare's retirement of `@cf/meta/llama-3.2-3b-instruct` (`HTTP 410 Gone` as of 2026-11-20) and prompted migrating `CF_MODEL` to **`@cf/google/gemma-4-26b-a4b-it`** (verified live 1-shot `valid_json=True`, `16870.3ms`) plus adding immediate HTTP `410` circuit-opening in `llm_router.py`.

**Reproduce it yourself:**
```bash
cd backend
python -m evals.run_eval --mode offline            # CI-safe deterministic baseline (0 API calls)
python -m evals.run_eval --mode live --delay 2.1   # Live Groq -> Gemini -> Cloudflare run
```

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
    <sub>See <a href="docs/assets/README.md">docs/assets/README.md</a> for capture guidelines.</sub>
  </p>
</details>

---

## Architecture

Built with 1M-user distributed systems patterns engineered to run at **$0/month** on free tiers (Vercel, Render Free, Neon Postgres, Upstash Redis, GitHub Actions, and free-tier LLM APIs).

```mermaid
flowchart LR
    BROWSER["User Browser"] -->|"First-Party HttpOnly Cookies"| VERCEL["Next.js 15 on Vercel"]
    VERCEL -->|"Reverse Proxy /auth & /api/v1"| API["Render FastAPI Modular Routers + Embedded TriageWorker"]

    GMAIL["Gmail Inbox"] -->|"Push Notification"| PUBSUB["Google Cloud Pub/Sub"]
    PUBSUB -->|"RS256 Local JWKS POST"| API

    API -->|"Token-Owned Lua Lock + sync:dirty"| REDIS["Upstash Redis (Locks, GETDEL Tokens, Circuit Breakers, Rate Limits, Cache)"]
    API -->|"Paginated history.list + 404 Fallback"| GMAIL
    API -->|"ON CONFLICT DO NOTHING"| PG["Neon Postgres (email_jobs SKIP LOCKED, Reaper, schema_migrations)"]

    PG -->|"Event Wakeup + SKIP LOCKED"| WORKER["Triage Pipeline (ATS-Safe Stage 1 -> Stage 2)"]
    REDIS -->|"Rules Cache + Fallback"| WORKER
    WORKER -->|"Groq -> Gemini -> Cloudflare gemma-4-26b-a4b-it"| ROUTER["3-Provider Circuit-Breaking LLM Router"]
    WORKER -->|"messages.modify Only (Safe Mode / Auto-Clean)"| GMAIL
    WORKER -->|"Idempotent telegram_sent_at Alert / Daily Brief"| TG["Telegram Bot"]

    GHA["GitHub Actions (ci.yml, renew-watches.yml, daily-digest.yml)"] -->|"PG16 + Redis 7 CI & Authenticated Crons"| API
```

> Full sequence diagrams, ATS-safe triage waterfall, circuit breaker state machine, auth flow, 5-table ERD, failure-mode matrix, and 1M-user scaling blueprint live in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## Engineering Highlights

| Pattern | Implementation | Why It Matters |
| --- | --- | --- |
| **Push-Over-Poll Ingestion** | Gmail `users.watch` → Pub/Sub local RS256 JWKS webhook → token-owned Lua lock + `sync:dirty` loop → paginated `history.list` (with `404` fallback) | Sub-second ingestion with zero dropped burst events and minimal Gmail quota usage |
| **ACID Queue + Visibility Reaper** | Postgres `email_jobs` (`UNIQUE (user_id, gmail_message_id)`, partial pending + processing indexes), `FOR UPDATE SKIP LOCKED`, `asyncio.Event` wakeup, and 5-min stuck-job reaper | Zero duplicate processing and automatic crash recovery with no Kafka/RabbitMQ ops cost |
| **ATS-Safe Two-Stage Filtering** | Redis-cached 4-tier rules (with Postgres fallback), multi-domain work/college `To:`/`Cc:` checks, and high-signal `List-Unsubscribe` protection resolve before LLM inference | Saves tokens while protecting interviews, assessments, and OTPs from false archiving |
| **3-Provider Circuit Breaker** | Groq → Gemini → Cloudflare Workers AI with Redis `CLOSED` / `OPEN` / `HALF_OPEN` state, single-probe lock, immediate `OPEN` on `429`/`410`, backoff + 20% jitter, and DLQ | Resilient to free-tier rate limits, transient outages, and retired models |
| **Prompt-Injection Defense** | `250 KB` HTML cap, off-loop (`asyncio.to_thread`) BeautifulSoup sanitization, hidden-CSS/comment/quote stripping, `<untrusted_email>` XML delimiting, strict Pydantic JSON | Malicious emails cannot block the event loop, hijack classification, or trigger actions |
| **Security & Multi-Tenancy** | AES-256-GCM encrypted OAuth tokens (`BYTEA`), `refresh_token` preservation on re-login, `HttpOnly` HS256 cookies, fail-closed startup secrets, `hmac.compare_digest`, `GETDEL` Telegram tokens, `chat_id` callback checks, Redis sliding-window rate limits | Zero plaintext credentials at rest, strict tenant isolation, zero account-takeover paths |
| **Modular Architecture & CI** | `routers/{auth,webhooks,cron,emails,settings}.py`, `deps.py`, `logging_utils.py`, pinned `requirements.txt`, 3 idempotent migrations (`001`–`003`), **32 CI tests** (real Postgres 16 + Redis 7), `15.6 kB` `/` route, `0` `setInterval` polling | Clean maintainability and regression safety on every push |

---

## Project Structure

```text
MailSquish/
├── backend/
│   ├── app/
│   │   ├── main.py              # Slim FastAPI factory, pooled httpx client, X-Request-ID middleware
│   │   ├── deps.py              # get_current_user, rate limiting, constant-time secret checks
│   │   ├── logging_utils.py     # Structured JSON logging (request_id, job_id)
│   │   ├── routers/             # auth.py, webhooks.py, cron.py, emails.py, settings.py
│   │   ├── db.py                # PostgresRedisStore + InMemoryDemoStore + advisory-locked migrations
│   │   ├── worker.py            # Event-driven async worker + 5-min stuck-job reaper
│   │   ├── pipeline.py          # ATS-safe Stage 1/2 triage, Safe Mode, Quiet Hours, telegram_sent_at
│   │   ├── llm_router.py        # Groq -> Gemini -> Cloudflare circuit breaker (HALF_OPEN single probe)
│   │   ├── gmail_client.py      # messages.modify only, paginated history.list, 429 backoff
│   │   ├── sanitizer.py         # 250 KB cap, quote/hidden-CSS stripping, <untrusted_email> XML wrapper
│   │   ├── security.py          # AES-256-GCM, HS256 cookies, local RS256 Google JWKS verifier
│   │   └── telegram.py          # Instant alerts, Daily Brief, strict chat_id callback ownership
│   ├── migrations/              # 001_init.sql, 002_product_v2.sql, 003_hardening.sql
│   ├── evals/                   # dataset.json (60 labeled emails), run_eval.py (--mode offline|live)
│   ├── tests/                   # 31 unit tests + 1 real Postgres 16 / Redis 7 integration test
│   └── requirements.txt         # Fully pinned dependencies (==)
├── frontend/                    # Next.js 15.5 (Obsidian / Porcelain Precision UI, 15.6 kB main route)
├── docs/                        # ARCHITECTURE.md, SECURITY_AND_PRIVACY.md, SETUP_GUIDE.md, API_REFERENCE.md
├── infra/                       # docker-compose.yml, DEPLOYMENT.md
└── .github/workflows/           # ci.yml, renew-watches.yml, daily-digest.yml
```

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | Next.js `15.5.31` (App Router, TypeScript), Tailwind CSS, Motion (`motion/react`), Lucide Icons, `Geist` & `Geist_Mono` (Obsidian / Porcelain Precision theme, dark default) |
| **Backend API & Worker** | Python `3.12+`, FastAPI `0.168.3`, `asyncio`, `asyncpg`, `httpx` (pooled), `beautifulsoup4`, `pydantic-settings`, `tzdata` |
| **Data & Queue** | PostgreSQL `16` (Neon serverless pooled + direct, advisory-locked migrations), Redis `7` (Upstash TLS) |
| **LLM Failover Router** | Groq (`openai/gpt-oss-20b`) → Google Gemini (`gemini-3.5-flash-lite`) → Cloudflare Workers AI (`@cf/google/gemma-4-26b-a4b-it`) |
| **Notifications & Feedback** | Telegram Bot API (single-use `GETDEL` link tokens, idempotent alerts, hourly timezone-aware Daily Brief) |
| **Auth & Security** | Google OAuth 2.0 (`gmail.modify`), `cryptography` (AES-256-GCM), `PyJWT[crypto]` (HS256 cookies + local RS256 Google Pub/Sub JWKS) |
| **Hosting & CI/CD** | Vercel (first-party rewrite proxy), Render (Docker FastAPI + embedded worker), GitHub Actions (`ci.yml`, `renew-watches.yml`, `daily-digest.yml`) |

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
npm install --legacy-peer-deps
npm run dev
```

Open `http://localhost:3000` and click **Try interactive demo**.

```bash
# 4. Run tests (31 offline unit tests; +1 live PG16/Redis 7 test when TEST_DATABASE_URL & TEST_REDIS_URL are set)
cd backend
pytest -v

# 5. Run the 60-email classification benchmark
python -m evals.run_eval --mode offline
```

> Ready for real Gmail push triage, Neon, Upstash, Telegram, Render, and Vercel at **$0/month**? Follow the step-by-step **[docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)**.

---

## Documentation Index

| Document | Contents |
| --- | --- |
| **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** | Modular service map, 5 Mermaid diagrams, trade-offs, failure modes, and 1M-user scaling blueprint |
| **[docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md)** | Zero-deletion invariant, AES-256-GCM envelope, local JWKS, `GETDEL` Telegram auth, rate limits, and prompt-injection defense |
| **[docs/API_REFERENCE.md](docs/API_REFERENCE.md)** | Complete FastAPI endpoint reference verified directly against `backend/app/routers/*` and `main.py` |
| **[docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)** | Local dev, Docker Compose, full $0 production deployment, CI/eval instructions, complete env var matrix, and troubleshooting |
| **[infra/DEPLOYMENT.md](infra/DEPLOYMENT.md)** | Quick deployment checklist (points to `docs/SETUP_GUIDE.md` as source of truth) |
