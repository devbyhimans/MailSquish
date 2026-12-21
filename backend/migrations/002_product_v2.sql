-- =============================================================================
-- MailSquish Product V2 — Strictly Additive, Idempotent Migration
-- Safe to run repeatedly on live production Neon Postgres.
-- NEVER drops tables or wipes existing user data.
-- =============================================================================

-- 1. Extend users table with consumer product controls & digest/quiet-hours prefs
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS safe_mode BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS paused_until TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS work_domain TEXT NULL,
    ADD COLUMN IF NOT EXISTS category_prefs JSONB NOT NULL DEFAULT '{"work":"instant","jobs":"instant","banks":"instant","travel":"instant","shopping":"daily_summary","newsletters":"auto_skip"}'::jsonb,
    ADD COLUMN IF NOT EXISTS keyword_boosters TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    ADD COLUMN IF NOT EXISTS digest_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS digest_hour SMALLINT NOT NULL DEFAULT 19,
    ADD COLUMN IF NOT EXISTS user_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    ADD COLUMN IF NOT EXISTS quiet_hours_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS quiet_start_hour SMALLINT NOT NULL DEFAULT 23,
    ADD COLUMN IF NOT EXISTS quiet_end_hour SMALLINT NOT NULL DEFAULT 8,
    ADD COLUMN IF NOT EXISTS last_digest_sent_at TIMESTAMPTZ NULL;

-- 2. Upgrade sender_rules to 4-tier People & Companies priorities
DO $$
DECLARE
    con_rec RECORD;
    needs_upgrade BOOLEAN := FALSE;
BEGIN
    -- Check if any existing CHECK constraint on sender_rules.action lacks the 4-tier values
    FOR con_rec IN
        SELECT c.conname, pg_get_constraintdef(c.oid) AS condef
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
        WHERE t.relname = 'sender_rules'
          AND c.contype = 'c'
          AND a.attname = 'action'
    LOOP
        IF con_rec.condef NOT LIKE '%super_important%' THEN
            EXECUTE format('ALTER TABLE sender_rules DROP CONSTRAINT %I', con_rec.conname);
            needs_upgrade := TRUE;
        END IF;
    END LOOP;
END $$;

-- Migrate legacy 2-tier rows safely
UPDATE sender_rules SET action = 'super_important' WHERE action = 'vip';
UPDATE sender_rules SET action = 'always_skip' WHERE action = 'mute';

-- Add named 4-tier CHECK constraint idempotently
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        WHERE t.relname = 'sender_rules'
          AND c.conname = 'sender_rules_action_check'
    ) THEN
        ALTER TABLE sender_rules
            ADD CONSTRAINT sender_rules_action_check
            CHECK (action IN ('super_important', 'keep_inbox', 'daily_summary', 'always_skip'));
    END IF;
END $$;

ALTER TABLE sender_rules
    ADD COLUMN IF NOT EXISTS label TEXT NULL;

-- 3. Upgrade processed_emails for actionable bullets & Daily Brief tracking
ALTER TABLE processed_emails
    ADD COLUMN IF NOT EXISTS summary_bullets JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS action_needed TEXT NULL,
    ADD COLUMN IF NOT EXISTS included_in_digest BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS deferred_alert BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_processed_emails_digest_pending
    ON processed_emails (user_id, created_at DESC)
    WHERE included_in_digest = FALSE;
