-- =============================================================================
-- MailSquish — Initial PostgreSQL Schema (001_init.sql)
-- Tables: users, sender_rules, email_jobs, processed_emails
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id        TEXT UNIQUE,
    email               TEXT NOT NULL UNIQUE,
    display_name        TEXT NOT NULL DEFAULT '',
    oauth_token_enc     BYTEA,
    last_history_id     TEXT,
    watch_expires_at    TIMESTAMPTZ,
    interests_prompt    TEXT NOT NULL DEFAULT 'Job interviews, engineering opportunities, bank alerts, OTPs, flight tickets, and urgent personal messages.',
    telegram_chat_id    TEXT,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Idempotent upgrade for databases created before auth_user_id was added
ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_user_id TEXT UNIQUE;

CREATE TABLE IF NOT EXISTS sender_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pattern         TEXT NOT NULL,
    pattern_type    TEXT NOT NULL CHECK (pattern_type IN ('email', 'domain')),
    action          TEXT NOT NULL CHECK (action IN ('vip', 'mute')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, pattern)
);

CREATE INDEX IF NOT EXISTS idx_sender_rules_user
    ON sender_rules (user_id);

CREATE TABLE IF NOT EXISTS email_jobs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    gmail_message_id    TEXT NOT NULL,
    history_id          TEXT,
    payload_json        JSONB,
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'processing', 'done', 'dlq')),
    attempts            INTEGER NOT NULL DEFAULT 0,
    max_attempts        INTEGER NOT NULL DEFAULT 5,
    next_run_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at           TIMESTAMPTZ,
    last_error          TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, gmail_message_id)
);

CREATE INDEX IF NOT EXISTS idx_email_jobs_pending
    ON email_jobs (next_run_at ASC, created_at ASC)
    WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS processed_emails (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id              UUID REFERENCES email_jobs(id) ON DELETE SET NULL,
    gmail_message_id    TEXT NOT NULL,
    sender              TEXT NOT NULL,
    subject             TEXT NOT NULL,
    snippet             TEXT NOT NULL DEFAULT '',
    stage_resolved      TEXT NOT NULL CHECK (stage_resolved IN ('stage1', 'stage2')),
    bucket              TEXT NOT NULL CHECK (bucket IN ('urgent', 'interesting', 'useless', 'uncertain')),
    confidence          DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    summary             TEXT NOT NULL,
    reason              TEXT NOT NULL DEFAULT '',
    llm_provider        TEXT,
    latency_ms          INTEGER NOT NULL DEFAULT 0,
    gmail_action        TEXT NOT NULL DEFAULT 'left_in_inbox',
    user_override       TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, gmail_message_id)
);

CREATE INDEX IF NOT EXISTS idx_processed_emails_user_created
    ON processed_emails (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_processed_emails_bucket
    ON processed_emails (user_id, bucket);
