"""Strict Pydantic schemas for LLM output validation, webhooks, simulator, and dashboard APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

Bucket = Literal["urgent", "interesting", "useless"]
StoredBucket = Literal["urgent", "interesting", "useless", "uncertain"]
StageResolved = Literal["stage1", "stage2"]
RuleAction = Literal["vip", "mute"]
RulePatternType = Literal["email", "domain"]
JobStatus = Literal["pending", "processing", "done", "dlq"]
CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class TriageDecision(BaseModel):
    """Strict JSON output contract required from Stage 2 LLM providers."""

    bucket: Bucket
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=300)
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("bucket", mode="before")
    @classmethod
    def normalize_bucket(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value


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


class InterestsUpdateRequest(BaseModel):
    interests_prompt: str = Field(min_length=3, max_length=1500)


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
    reason: str
    llm_provider: Optional[str] = None
    latency_ms: int
    gmail_action: str
    user_override: Optional[str] = None
    created_at: datetime


class SenderRuleOut(BaseModel):
    id: str
    pattern: str
    pattern_type: RulePatternType
    action: RuleAction
    created_at: datetime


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
