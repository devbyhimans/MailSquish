"""Strict Pydantic schemas for LLM output validation, webhooks, simulator, and dashboard APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

Bucket = Literal["urgent", "interesting", "useless"]
StoredBucket = Literal["urgent", "interesting", "useless", "uncertain"]
StageResolved = Literal["stage1", "stage2"]
RuleAction = Literal["super_important", "keep_inbox", "daily_summary", "always_skip"]
RulePatternType = Literal["email", "domain"]
EmailCategory = Literal["work", "jobs", "banks", "travel", "shopping", "newsletters", "other"]
CategoryAction = Literal["instant", "daily_summary", "auto_skip"]
PauseMode = Literal["1h", "tomorrow", "indefinite", "resume"]
JobStatus = Literal["pending", "processing", "done", "dlq"]
CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]

_LEGACY_RULE_ACTION_MAP: Dict[str, str] = {
    "vip": "super_important",
    "mute": "always_skip",
}


class TriageDecision(BaseModel):
    """Strict JSON output contract required from Stage 2 LLM providers."""

    bucket: Bucket
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=300)
    summary_bullets: List[str] = Field(default_factory=list, max_length=2)
    action_needed: Optional[str] = None
    category: EmailCategory = "other"
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("bucket", mode="before")
    @classmethod
    def normalize_bucket(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: Any) -> str:
        if not isinstance(value, str):
            return "other"
        norm = value.strip().lower()
        if norm in ("work", "jobs", "banks", "travel", "shopping", "newsletters", "other"):
            return norm
        return "other"

    @field_validator("action_needed", mode="before")
    @classmethod
    def normalize_action_needed(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        s = str(value).strip()
        if not s or s.lower() in ("null", "none", "n/a"):
            return None
        return s[:28].rstrip()

    @field_validator("summary_bullets", mode="before")
    @classmethod
    def normalize_bullets(cls, value: Any) -> List[str]:
        if not value:
            return []
        if isinstance(value, str):
            s = value.strip()
            return [s[:200]] if s else []
        if isinstance(value, list):
            cleaned = [str(item).strip()[:200] for item in value if str(item).strip()]
            return cleaned[:2]
        return []


class EmailPayload(BaseModel):
    """Normalized email message passed into Stage 1 & Stage 2 pipeline."""

    gmail_message_id: str
    sender: str
    subject: str
    body_html: str = ""
    body_text: str = ""
    snippet: str = ""
    headers: Dict[str, str] = Field(default_factory=dict)
    history_id: Optional[str] = None


class GmailPubSubMessage(BaseModel):
    """Google Cloud Pub/Sub push message wrapper."""

    data: str
    messageId: Optional[str] = None
    publishTime: Optional[str] = None


class GmailWebhookPayload(BaseModel):
    """POST /webhooks/gmail payload from Google Cloud Pub/Sub."""

    message: GmailPubSubMessage
    subscription: Optional[str] = None


class TelegramCallbackQuery(BaseModel):
    """Subset of Telegram CallbackQuery update."""

    id: str
    data: str
    from_user: Optional[Dict[str, Any]] = Field(default=None, alias="from")
    message: Optional[Dict[str, Any]] = None


class TelegramWebhookPayload(BaseModel):
    """POST /webhooks/telegram update payload."""

    update_id: Optional[int] = None
    callback_query: Optional[TelegramCallbackQuery] = None
    message: Optional[Dict[str, Any]] = None


class SimulateEmailRequest(BaseModel):
    """POST /api/simulate-email payload for the interactive sandbox simulator."""

    preset: Optional[
        Literal["bank_alert", "recruiter_interview", "saas_newsletter", "prompt_injection"]
    ] = None
    sender: Optional[str] = None
    subject: Optional[str] = None
    body_html: Optional[str] = None
    headers: Dict[str, str] = Field(default_factory=dict)
    gmail_message_id: Optional[str] = None
    process_immediately: bool = True


class SenderRuleCreate(BaseModel):
    pattern: str = Field(min_length=2, max_length=200)
    pattern_type: RulePatternType = "email"
    action: RuleAction
    label: Optional[str] = Field(default=None, max_length=60)

    @field_validator("action", mode="before")
    @classmethod
    def normalize_action(cls, value: Any) -> str:
        if isinstance(value, str):
            low = value.strip().lower()
            return _LEGACY_RULE_ACTION_MAP.get(low, low)
        return value

    @field_validator("pattern", mode="before")
    @classmethod
    def normalize_pattern(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip().lower().lstrip("@")
        return value


class InterestsUpdateRequest(BaseModel):
    interests_prompt: str = Field(min_length=3, max_length=1500)


class SettingsUpdateRequest(BaseModel):
    safe_mode: Optional[bool] = None
    work_domain: Optional[str] = Field(default=None, max_length=500)
    category_prefs: Optional[Dict[str, CategoryAction]] = None
    keyword_boosters: Optional[List[str]] = None
    interests_prompt: Optional[str] = Field(default=None, max_length=1500)
    interest_prompt: Optional[str] = Field(default=None, max_length=1500)
    digest_enabled: Optional[bool] = None
    digest_hour: Optional[int] = Field(default=None, ge=0, le=23)
    user_timezone: Optional[str] = Field(default=None, max_length=64)
    quiet_hours_enabled: Optional[bool] = None
    quiet_start_hour: Optional[int] = Field(default=None, ge=0, le=23)
    quiet_end_hour: Optional[int] = Field(default=None, ge=0, le=23)

    @field_validator("work_domain", mode="before")
    @classmethod
    def normalize_domain(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, list):
            parts = [str(item) for item in value]
        else:
            parts = str(value).replace(";", ",").split(",")
        seen = set()
        cleaned: List[str] = []
        for raw in parts:
            s = raw.strip().lower().lstrip("@")
            if "@" in s:
                s = s.split("@", 1)[1].strip()
            if s and s not in seen:
                seen.add(s)
                cleaned.append(s)
        return ", ".join(cleaned[:15]) if cleaned else None

    @field_validator("keyword_boosters", mode="before")
    @classmethod
    def normalize_keywords(cls, value: Any) -> Optional[List[str]]:
        if value is None:
            return None
        if not isinstance(value, list):
            return None
        seen = set()
        out: List[str] = []
        for item in value:
            kw = str(item).strip()
            low = kw.lower()
            if kw and low not in seen and len(kw) <= 60:
                seen.add(low)
                out.append(kw)
        return out[:30]


class PauseRequest(BaseModel):
    mode: PauseMode


class MoveEmailRequest(BaseModel):
    destination: Literal["inbox", "cleaned"]


class ProviderHealth(BaseModel):
    provider: str
    model: str
    state: CircuitState
    consecutive_failures: int = 0
    retry_after_seconds: int = 0
    configured: bool = False


class ProcessedEmailOut(BaseModel):
    id: str
    gmail_message_id: str
    sender: str
    subject: str
    snippet: str
    stage_resolved: StageResolved
    bucket: StoredBucket
    confidence: float
    summary: str
    summary_bullets: List[str] = Field(default_factory=list)
    action_needed: Optional[str] = None
    reason: str
    llm_provider: Optional[str] = None
    latency_ms: int
    gmail_action: str
    user_override: Optional[str] = None
    included_in_digest: bool = False
    deferred_alert: bool = False
    created_at: datetime


class PreviewEmailItem(BaseModel):
    gmail_message_id: str
    sender: str
    subject: str
    snippet: str
    bucket: StoredBucket
    summary: str
    summary_bullets: List[str] = Field(default_factory=list)
    action_needed: Optional[str] = None
    reason: str
    would_clean: bool = False
    safe_mode: bool = True


class PreviewRecentResponse(BaseModel):
    source: Literal["gmail", "sample"]
    safe_mode: bool
    items: List[PreviewEmailItem]


class SenderRuleOut(BaseModel):
    id: str
    pattern: str
    pattern_type: RulePatternType
    action: RuleAction
    label: Optional[str] = None
    created_at: datetime

    @field_validator("action", mode="before")
    @classmethod
    def map_legacy_action(cls, value: Any) -> str:
        if isinstance(value, str):
            low = value.strip().lower()
            return _LEGACY_RULE_ACTION_MAP.get(low, low)
        return value


class OverviewStats(BaseModel):
    total_processed: int
    stage1_count: int
    stage2_count: int
    stage1_hit_rate: float
    rescued_count: int
    filtered_count: int
    uncertain_count: int
    pending_jobs: int
    dlq_jobs: int
    providers: List[ProviderHealth]
    recent_emails: List[ProcessedEmailOut]
