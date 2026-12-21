# MailSquish — Security & Privacy Architecture

MailSquish handles sensitive inbox metadata and OAuth credentials. Every layer of the system follows defense-in-depth principles verified directly in `backend/app/security.py`, `backend/app/sanitizer.py`, `backend/app/gmail_client.py`, `backend/app/pipeline.py`, and `backend/app/main.py`.

---

## 1. Zero-Deletion Safety Invariant

- **Hard rule enforced statically and at runtime:** MailSquish **never** invokes Gmail's `messages.delete` or `messages.trash` endpoints.
- Only `messages.modify` is used:
  - **Safe Mode ON (default for all users):** Adds the `MailSquish/Cleaned` label while keeping every message inside `INBOX` (`gmail_action = "labeled_safe_mode"`).
  - **Auto-Clean (explicit user opt-in):** Adds `MailSquish/Cleaned` and removes `INBOX` (`gmail_action = "moved_to_cleaned"`).
  - **Confidence Guard:** Messages classified as `useless` with confidence `< 0.80` (configurable via `CLASSIFICATION_ARCHIVE_THRESHOLD`) are marked `uncertain` and left completely untouched in `INBOX`.
- OAuth requests only `openid email profile https://www.googleapis.com/auth/gmail.modify` — never full mail deletion scope (`https://mail.google.com/`).
- Automated regression test `test_10_watch_renewal_and_safety_guards` statically scans backend source files to guard against accidental delete calls.

---

## 2. Data Minimization

MailSquish stores the minimum data required to render summaries, support Daily Briefs, and allow undo/restore:
- **Stored in Postgres:** `gmail_message_id`, `sender`, `subject`, truncated plain-text `snippet`, AI `summary`, 1–2 `summary_bullets`, short `action_needed` tag (max 28 chars), plain-English `reason`, and classification metadata.
- **Never stored:** Raw MIME messages, full HTML bodies (unless explicitly injected in `DEMO_MODE` simulator), email attachments, or plaintext OAuth tokens.

---

## 3. Encryption at Rest (AES-256-GCM)

Google OAuth token bundles (`access_token`, `refresh_token`, `expires_at`) are encrypted before being written to `users.oauth_token_enc` (`BYTEA`) using authenticated **AES-256-GCM** (`backend/app/security.py`):

```text
Wire Format (BYTEA):
  [ 1 byte: version 0x01 ] [ 12 bytes: random OS nonce ] [ ciphertext || 16-byte GCM auth tag ]
```

- Key is a 32-byte key loaded strictly from base64-encoded `TOKEN_ENCRYPTION_KEY`.
- Production (`DEMO_MODE=false`) fails closed if `TOKEN_ENCRYPTION_KEY` is missing or not 32 bytes.
- Every token refresh re-encrypts the updated bundle with a fresh 12-byte `os.urandom(12)` nonce.
- Tampering or wrong-key decryption raises `InvalidTag` and fails safely.
- `/auth/me` and all API serializers explicitly exclude `oauth_token_enc` — encrypted or decrypted tokens never leave the backend.

---

## 4. Authentication & Multi-Tenant Isolation

1. **CSRF Protection (`oauth_state`):**
   - `GET /auth/google` generates a 32-byte `secrets.token_urlsafe(32)` state token stored in an `HttpOnly` cookie (`oauth_state`, 10-minute TTL).
   - `GET /auth/google/callback` validates `state` using constant-time `hmac.compare_digest()` and returns `400` on missing/mismatched state, then clears `oauth_state`.
2. **Signed `HttpOnly` Session Cookies:**
   - Upon successful login, FastAPI issues an **HMAC-SHA256 (HS256)** JWT stored in `mailsquish_session` (`HttpOnly`, `Secure` in prod, `SameSite=Lax` with Vercel reverse proxy, 7-day max-age).
   - Claims are minimal: `{ "user_id", "email", "iat", "exp" }`.
   - `SESSION_SECRET` is required when `DEMO_MODE=false`.
3. **Strict CORS:**
   - `CORSMiddleware` enables `allow_credentials=True` exclusively for origins listed in `ALLOWED_ORIGINS` / `FRONTEND_URL`. Wildcard `"*"` is explicitly stripped inside `Settings.cors_origins`.
4. **Per-Tenant Authorization:**
   - Every user-facing `/api/*` endpoint depends on `Depends(get_current_user)` (returns `401` if unauthenticated).
   - Every SQL query in `db.py` scopes reads, updates, moves, and deletes with `WHERE user_id = $1`. Cross-tenant IDs return `404` (`test_12_multi_tenant_isolation`).
5. **Demo Route Isolation:**
   - `POST /auth/demo-login` returns `404` whenever `DEMO_MODE=false`.

---

## 5. Webhook & Internal Cron Authentication

| Endpoint | Production Verification | Demo Bypass? |
| --- | --- | :---: |
| `POST /webhooks/gmail` | Google Cloud Pub/Sub OIDC Bearer JWT verified via Google `tokeninfo`: checks `iss` (`accounts.google.com`), `exp`, `aud` (`GOOGLE_PUBSUB_AUDIENCE`), `email` (`GOOGLE_PUBSUB_SERVICE_ACCOUNT`), and `email_verified=true`. | Only when `DEMO_MODE=true` |
| `POST /webhooks/telegram` | Validates `X-Telegram-Bot-Api-Secret-Token` header against `TELEGRAM_WEBHOOK_SECRET`. | Only when `DEMO_MODE=true` |
| `POST /internal/cron/renew-watches` | Validates `X-Cron-Secret` header against `CRON_SECRET`. | Only when `DEMO_MODE=true` |
| `POST /internal/cron/daily-digest` | Validates `X-Cron-Secret` header against `CRON_SECRET`. | Only when `DEMO_MODE=true` |
| `POST /internal/cron/drain-queue` | Validates `X-Cron-Secret` header against `CRON_SECRET`. | Only when `DEMO_MODE=true` |

---

## 6. Prompt-Injection Defense in Depth

Untrusted email content can contain adversarial instructions trying to force spam into **Important**. MailSquish mitigates this across 6 independent layers:

1. **Quoted Thread Removal:** Strips `<div class="gmail_quote">`, `<blockquote>`, `<div class="yahoo_quoted">`, `>` lines, and `"On ... wrote:"` blocks before truncation so attackers cannot hide payloads inside forged replies.
2. **HTML & Hidden CSS Stripping (`backend/app/sanitizer.py`):**
   - Decomposes dangerous/non-content tags: `<script>`, `<style>`, `<noscript>`, `<iframe>`, `<object>`, `<embed>`, `<svg>`, `<head>`.
   - Strips HTML comments (`<!-- ... -->`).
   - Removes hidden elements using `hidden`, `aria-hidden="true"`, or inline CSS matching `display:none`, `visibility:hidden`, `font-size:0`, `opacity:0`, `color:transparent/#fff/white`, `max-height:0`, or `overflow:hidden; height:0`.
3. **Strict Length Truncation:** Body text is truncated to `600` characters before entering any LLM prompt.
4. **XML Delimiter Isolation & Breakout Neutralization:** Escapes any literal `<untrusted_email` or `</untrusted_email` inside email content and wraps fields inside `<untrusted_email>...</untrusted_email>`. The system prompt explicitly treats delimited content as passive data.
5. **Strict Pydantic JSON Validation:** `TriageDecision` enforces exact allowed enum values (`bucket`, `category`), `confidence` bounds (`0.0`–`1.0`), `summary_bullets` max length (`2`), and `action_needed` max length (`28` chars). Malformed JSON falls back safely to `uncertain` (`confidence=0.40`).
6. **Zero Tool-Calling Access:** LLM providers return passive JSON text only. They have **no** access to Gmail APIs, Telegram APIs, databases, or user rules.

---

## 7. Reporting & Revoking Access

- Users can sign out anytime (clears `mailsquish_session`).
- Users can revoke Gmail access instantaneously from [Google Account Permissions](https://myaccount.google.com/permissions). Once revoked, subsequent jobs encounter `invalid_grant` and move cleanly to `dlq` without retries.
- Public privacy policy is served at `/privacy` (`frontend/app/privacy/page.tsx`).
