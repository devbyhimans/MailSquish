# MailSquish — Security & Privacy Architecture

MailSquish handles sensitive inbox metadata and OAuth credentials. Every security control below is verified directly against `backend/app/security.py`, `backend/app/deps.py`, `backend/app/config.py`, `backend/app/sanitizer.py`, `backend/app/gmail_client.py`, `backend/app/telegram.py`, `backend/app/pipeline.py`, and `backend/app/routers/`.

---

## 1. Zero-Deletion Safety Invariant

- **Hard rule enforced statically and at runtime:** MailSquish **never** invokes Gmail's `messages.delete` or `messages.trash` endpoints.
- Only `messages.modify` is used:
  - **Safe Mode ON (default for all users):** Adds the `MailSquish/Cleaned` label while keeping every message inside `INBOX` (`gmail_action = "labeled_safe_mode"`).
  - **Auto-Clean (explicit user opt-in):** Adds `MailSquish/Cleaned` and removes `INBOX` (`gmail_action = "moved_to_cleaned"`).
  - **Confidence Guard:** Messages classified as `useless` with confidence `< 0.80` (`CLASSIFICATION_ARCHIVE_THRESHOLD`) are marked `uncertain` and left completely untouched in `INBOX`.
- OAuth requests only `openid email profile https://www.googleapis.com/auth/gmail.modify` — never full mail deletion scope (`https://mail.google.com/`).
- Automated test `test_10_watch_renewal_and_safety_guards` recursively scans every file in `backend/app/` (`rglob("*.py")`) to guard against accidental delete calls or hardcoded model IDs.

---

## 2. Data Minimization

MailSquish stores only what is needed to render summaries, build Daily Briefs, and support undo/restore:
- **Stored in Postgres:** `gmail_message_id`, `sender`, `subject`, truncated plain-text `snippet`, AI `summary`, 1–2 `summary_bullets`, short `action_needed` tag (max 28 chars), plain-English `reason`, `telegram_sent_at`, and classification metadata.
- **Never stored:** Raw MIME messages, full HTML bodies (unless explicitly injected in `DEMO_MODE` simulator), email attachments, or plaintext OAuth tokens.

---

## 3. Encryption at Rest & Refresh Token Safety (AES-256-GCM)

Google OAuth token bundles (`access_token`, `refresh_token`, `expires_at`) are encrypted before being written to `users.oauth_token_enc` (`BYTEA`) using authenticated **AES-256-GCM** (`backend/app/security.py`):

```text
Wire Format (BYTEA):
  [ 1 byte: version 0x01 ] [ 12 bytes: random OS nonce ] [ ciphertext || 16-byte GCM auth tag ]
```

- Key is a 32-byte key decoded from base64 `TOKEN_ENCRYPTION_KEY`.
- **Fail-Closed Startup (`Settings.validate_production_secrets()`):** When `DEMO_MODE=false`, FastAPI refuses to boot (`RuntimeError`) if `TOKEN_ENCRYPTION_KEY` (validated to be exactly 32 bytes), `SESSION_SECRET`, `CRON_SECRET`, or `TELEGRAM_WEBHOOK_SECRET` (when `TELEGRAM_BOT_TOKEN` is set) is missing.
- Every token refresh re-encrypts the updated bundle with a fresh `os.urandom(12)` nonce.
- **Refresh-Token Preservation on Re-Login:** In `GET /auth/google/callback`, if Google omits `refresh_token` for an existing user, the backend decrypts `oauth_token_enc` and preserves the prior `refresh_token`, then clears `gmail_needs_reconnect = FALSE`.
- **Revocation Handling:** When Google returns `invalid_grant`, affected jobs move straight to `dlq` and `users.gmail_needs_reconnect` is set to `TRUE` so the dashboard surfaces a calm **Reconnect Gmail** prompt.
- Tampering or wrong-key decryption raises `InvalidTag` and fails safely.
- `safe_user_response()` and `/auth/me` strictly exclude `oauth_token_enc`.

---

## 4. Authentication, Multi-Tenancy & Rate Limiting

1. **CSRF Protection (`oauth_state`):**
   - `GET /auth/google` generates a 32-byte `secrets.token_urlsafe(32)` state token stored in an `HttpOnly` cookie (`oauth_state`, 10-minute TTL).
   - `GET /auth/google/callback` validates `state` using constant-time `hmac.compare_digest()` (`400` on mismatch), then clears `oauth_state`.
2. **Signed First-Party `HttpOnly` Session Cookies:**
   - FastAPI issues an **HMAC-SHA256 (HS256)** JWT in `mailsquish_session` (`HttpOnly`, `Secure` in prod, `SameSite=Lax` via Vercel reverse proxy, 7-day max-age).
   - Minimal claims: `{ "user_id", "email", "iat", "exp" }`.
3. **Strict CORS Allowlist:**
   - `CORSMiddleware` enables `allow_credentials=True` exclusively for explicit origins from `ALLOWED_ORIGINS` and `FRONTEND_URL`. Wildcard `"*"` is stripped in `Settings.cors_origins`.
4. **Per-Tenant Authorization:**
   - Every user-facing `/api/*` endpoint depends on `Depends(get_current_user)` (`401` if unauthenticated).
   - Every SQL query scopes reads, updates, moves, and deletes with `WHERE user_id = $1`. Cross-tenant IDs return `404`.
5. **Redis Sliding-Window Rate Limiting (`backend/app/deps.py`):**
   - Authenticated `/api/*` routes: **`60` req / min / user** (`API_RATE_LIMIT_PER_MINUTE`).
   - Read-only `POST /api/preview-recent`: **`10` req / min / user** (`PREVIEW_RATE_LIMIT_PER_MINUTE`).
   - OAuth routes (`/auth/google`, `/auth/google/callback`): **`20` req / min / IP** (`AUTH_RATE_LIMIT_PER_MINUTE`).
   - Excess requests return `HTTP 429` with a `Retry-After` header.
6. **Sandbox & Admin Route Isolation:**
   - `POST /auth/demo-login` and `POST /api/simulate-email` return **`404` when `DEMO_MODE=false`**.
   - In demo mode, `POST /api/simulate-email` claims strictly the caller's own job via `process_job_by_id(job_id, user_id)`.
   - `POST /api/router/reset` requires **`X-Cron-Secret`** (`403` for normal user cookies).

---

## 5. Telegram Security (Account-Takeover & Callback Ownership Controls)

- **No Raw Email Linking:** `POST /webhooks/telegram` explicitly rejects email-like arguments in `/start` (returns `linked: false`). Linking is permitted **only** through single-use `secrets.token_urlsafe(24)` tokens generated by authenticated `GET /api/telegram/link-url`.
- **Atomic One-Time Consumption:** `consume_telegram_link_token()` uses Redis **`GETDEL`** (with Lua `GET`+`DEL` fallback) so concurrent requests cannot redeem the same token twice.
- **Callback Ownership Verification:** `handle_telegram_callback()` requires `callback_query.message.chat.id`, resolves the owner user via `get_user_by_telegram_chat_id(chat_id)` first, and scopes `get_processed_by_message_id(msg_id, user_id=owner["id"])`. Mismatched or missing `chat_id` returns `{"ok": false, "error": "unauthorized"}` with zero mutations.
- **Alert Deduplication:** `processed_emails.telegram_sent_at` guarantees retries never send duplicate Telegram alerts.

---

## 6. Webhook & Internal Cron Authentication

All shared-secret checks use constant-time **`hmac.compare_digest()`** and fail closed whenever `DEMO_MODE=false`:

| Endpoint | Production Verification | Demo Bypass? |
| --- | --- | :---: |
| `POST /webhooks/gmail` | **Local RS256 JWKS** verification (`PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", cache_keys=True, lifespan=3600)` run via `asyncio.to_thread()`): validates signature, `iss` (`accounts.google.com`), `exp`, `aud` (`GOOGLE_PUBSUB_AUDIENCE`), `email` (`GOOGLE_PUBSUB_SERVICE_ACCOUNT`), and `email_verified=true`. | Only when `DEMO_MODE=true` |
| `POST /webhooks/telegram` | Constant-time `X-Telegram-Bot-Api-Secret-Token` vs `TELEGRAM_WEBHOOK_SECRET`. | Only when `DEMO_MODE=true` and secret empty |
| `POST /internal/cron/renew-watches` | Constant-time `X-Cron-Secret` vs `CRON_SECRET`. | Only when `DEMO_MODE=true` and secret empty |
| `POST /internal/cron/daily-digest` | Constant-time `X-Cron-Secret` vs `CRON_SECRET`. | Only when `DEMO_MODE=true` and secret empty |
| `POST /internal/cron/drain-queue` | Constant-time `X-Cron-Secret` vs `CRON_SECRET`. | Only when `DEMO_MODE=true` and secret empty |
| `POST /api/router/reset` | Constant-time `X-Cron-Secret` vs `CRON_SECRET`. | Only when `DEMO_MODE=true` and secret empty |

---

## 7. Prompt-Injection Defense in Depth

Untrusted email content can contain adversarial instructions trying to force spam into **Important**. MailSquish mitigates this across 7 independent layers:

1. **Bounded Input Size (`MAX_RAW_HTML_BYTES = 250_000`):** Caps raw HTML before BeautifulSoup parsing and offloads CPU work via `asyncio.to_thread()` so giant emails cannot stall the event loop.
2. **Quoted Thread Removal:** Strips `<div class="gmail_quote">`, `<blockquote>`, `<div class="yahoo_quoted">`, `<div class="outlook_quote">`, `>` lines, and `"On ... wrote:"` blocks before truncation.
3. **HTML & Hidden CSS Stripping (`backend/app/sanitizer.py`):**
   - Decomposes `<script>`, `<style>`, `<noscript>`, `<iframe>`, `<object>`, `<embed>`, `<svg>`, `<head>`, and HTML comments.
   - Removes hidden elements matching `hidden`, `aria-hidden="true"`, `display:none`, `visibility:hidden`, `font-size:0`, `opacity:0`, `color:transparent/#fff/white`, `max-height:0`, `overflow:hidden; height:0`, `text-indent: -...`, `left: -...`, or `clip: rect(0...)`.
4. **Strict Length Truncation:** Body text is truncated to `600` characters before entering any LLM prompt.
5. **XML Delimiter Isolation & Breakout Neutralization:** Escapes literal `<untrusted_email` / `</untrusted_email` tags and wraps fields inside `<untrusted_email>...</untrusted_email>`.
6. **Strict Pydantic JSON Validation:** `TriageDecision` enforces exact allowed enums (`bucket`, `category`), `confidence` bounds (`0.0`–`1.0`), `summary_bullets` max length (`2`), and `action_needed` max length (`28` chars). Malformed JSON falls back safely to `uncertain` (`confidence=0.40`).
7. **Zero Tool-Calling Access:** LLM providers return passive JSON text only — they have zero access to Gmail APIs, Telegram APIs, databases, or user rules.

*(Verified `5/5` prompt-injection emails safely classified as `useless` in the live 60-email benchmark.)*

---

## 8. Revoking Access & Privacy Policy

- Users can sign out anytime (clears `mailsquish_session`).
- Users can revoke Gmail access instantaneously from [Google Account Permissions](https://myaccount.google.com/permissions). Once revoked, subsequent jobs encounter `invalid_grant`, move cleanly to `dlq`, and flag `gmail_needs_reconnect = TRUE`.
- Public privacy policy is served at `/privacy` (`frontend/app/privacy/page.tsx`).
