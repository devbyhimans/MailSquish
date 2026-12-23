-- =============================================================================
-- MailSquish Production Hardening — Strictly Additive, Idempotent Migration
-- Safe to run repeatedly on live production Neon Postgres.
-- NEVER drops tables or wipes existing user data.
-- =============================================================================

-- 1. Version tracking table for advisory-locked migrations
CREATE TABLE IF NOT EXISTS schema_migrations (
    filename    TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Idempotent Telegram alert delivery tracking
ALTER TABLE processed_emails
    ADD COLUMN IF NOT EXISTS telegram_sent_at TIMESTAMPTZ NULL;

-- 3. Surface revoked/expired Gmail connections cleanly in Settings
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS gmail_needs_reconnect BOOLEAN NOT NULL DEFAULT FALSE;

-- 4. Indexes for tenant job listing and stuck-job visibility reaper
CREATE INDEX IF NOT EXISTS idx_email_jobs_user_status_created
    ON email_jobs (user_id, status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_email_jobs_processing_locked
    ON email_jobs (locked_at ASC)
    WHERE status = 'processing';
