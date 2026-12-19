export type Bucket = "urgent" | "interesting" | "useless" | "uncertain";
export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";
export type RuleAction = "vip" | "mute";
export type RulePatternType = "email" | "domain";

export interface ProviderHealth {
  provider: string;
  model: string;
  state: CircuitState;
  consecutive_failures: number;
  retry_after_seconds: number;
  configured: boolean;
}

export interface ProcessedEmail {
  id: string;
  gmail_message_id: string;
  sender: string;
  subject: string;
  snippet: string;
  stage_resolved: "stage1" | "stage2";
  bucket: Bucket;
  confidence: number;
  summary: string;
  reason: string;
  llm_provider: string | null;
  latency_ms: number;
  gmail_action: string;
  user_override: string | null;
  created_at: string;
}

export interface OverviewStats {
  total_processed: number;
  stage1_count: number;
  stage2_count: number;
  stage1_hit_rate: number;
  rescued_count: number;
  filtered_count: number;
  uncertain_count: number;
  pending_jobs: number;
  dlq_jobs: number;
  providers: ProviderHealth[];
  recent_emails: ProcessedEmail[];
}

export interface SenderRule {
  id: string;
  pattern: string;
  pattern_type: RulePatternType;
  action: RuleAction;
  created_at: string;
}

export interface SimulateStep {
  name: string;
  done: boolean;
  note?: string;
}

export interface SimulateResponse {
  status: string;
  gmail_message_id: string;
  deduplicated: boolean;
  steps: SimulateStep[];
  result: ProcessedEmail | null;
}

export type SimulatorPreset =
  | "bank_alert"
  | "recruiter_interview"
  | "saas_newsletter"
  | "prompt_injection";

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  interests_prompt: string;
  gmail_connected: boolean;
  telegram_connected: boolean;
  watch_expires_at: string | null;
  is_active: boolean;
}

export interface HealthStatus {
  status: string;
  service: string;
  demo_mode: boolean;
  store_type: string;
  neon_branch?: string;
}
