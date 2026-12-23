export type Bucket = "urgent" | "interesting" | "useless" | "uncertain";
export type RuleAction =
  | "super_important"
  | "keep_inbox"
  | "daily_summary"
  | "always_skip";
export type RulePatternType = "email" | "domain";
export type CategoryAction = "instant" | "daily_summary" | "auto_skip";
export type CategoryKey =
  | "work"
  | "jobs"
  | "banks"
  | "travel"
  | "shopping"
  | "newsletters";
export type PauseMode = "1h" | "tomorrow" | "indefinite" | "resume";

export type CategoryPrefs = Record<CategoryKey, CategoryAction>;

export interface ProcessedEmail {
  id: string;
  gmail_message_id: string;
  sender: string;
  subject: string;
  snippet: string;
  bucket: Bucket;
  summary: string;
  summary_bullets?: string[];
  action_needed?: string | null;
  reason: string;
  gmail_action: string;
  user_override: string | null;
  included_in_digest?: boolean;
  deferred_alert?: boolean;
  created_at: string;
}

export interface OverviewStats {
  total_processed: number;
  rescued_count: number;
  filtered_count: number;
  uncertain_count: number;
  recent_emails: ProcessedEmail[];
}

export interface SenderRule {
  id: string;
  pattern: string;
  pattern_type: RulePatternType;
  action: RuleAction;
  label?: string | null;
  created_at: string;
}

export interface PreviewEmailItem {
  gmail_message_id: string;
  sender: string;
  subject: string;
  snippet: string;
  bucket: Bucket;
  summary: string;
  summary_bullets: string[];
  action_needed?: string | null;
  reason: string;
  would_clean: boolean;
  safe_mode: boolean;
}

export interface PreviewRecentResponse {
  source: "gmail" | "sample";
  safe_mode: boolean;
  items: PreviewEmailItem[];
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  interests_prompt: string;
  gmail_connected: boolean;
  gmail_needs_reconnect?: boolean;
  telegram_connected: boolean;
  is_active: boolean;
  safe_mode: boolean;
  paused_until: string | null;
  work_domain: string | null;
  category_prefs: CategoryPrefs;
  keyword_boosters: string[];
  digest_enabled: boolean;
  digest_hour: number;
  user_timezone: string;
  quiet_hours_enabled: boolean;
  quiet_start_hour: number;
  quiet_end_hour: number;
  last_digest_sent_at: string | null;
}

export interface UserSettingsUpdate {
  safe_mode?: boolean;
  work_domain?: string | null;
  category_prefs?: Partial<CategoryPrefs>;
  keyword_boosters?: string[];
  interests_prompt?: string;
  digest_enabled?: boolean;
  digest_hour?: number;
  user_timezone?: string;
  quiet_hours_enabled?: boolean;
  quiet_start_hour?: number;
  quiet_end_hour?: number;
}

export interface HealthStatus {
  status: string;
  service: string;
  demo_mode: boolean;
}
