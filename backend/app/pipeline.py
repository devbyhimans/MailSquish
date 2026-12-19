"""Two-stage email triage pipeline: Stage 1 (deterministic) + Stage 2 (prompt-injection-safe LLM)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from app.config import Settings
from app.db import extract_email_and_domain
from app.gmail_client import GmailClient
from app.llm_router import LLMRouter
from app.sanitizer import build_triage_prompts, strip_html_and_hidden
from app.schemas import EmailPayload
from app.telegram import TelegramNotifier


def _match_sender_rule(sender: str, rules: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Match a sender address against cached VIP/Mute sender_rules (exact email or domain)."""
    email_addr, domain = extract_email_and_domain(sender)
    for rule in rules:
        pattern = str(rule.get("pattern", "")).strip().lower()
        ptype = rule.get("pattern_type", "email")
        if ptype == "email" and email_addr == pattern:
            return rule
        if ptype == "domain":
            rule_domain = pattern.split("@", 1)[1] if "@" in pattern else pattern
            if domain == rule_domain or domain.endswith("." + rule_domain):
                return rule
    return None


def _check_bulk_headers(headers: Dict[str, str]) -> Optional[str]:
    """Check deterministic RFC bulk/automated email headers."""
    lower = {k.lower(): str(v).strip().lower() for k, v in (headers or {}).items()}
    if lower.get("list-unsubscribe"):
        return "Header List-Unsubscribe present (bulk mailing list)."
    if lower.get("precedence") in ("bulk", "list", "junk"):
        return f"Header Precedence: {lower['precedence']}."
    auto_submitted = lower.get("auto-submitted", "")
    if auto_submitted and auto_submitted != "no":
        return f"Header Auto-Submitted: {auto_submitted}."
    return None


async def run_stage1_filter(
    email: EmailPayload,
    user_id: str,
    store: Any,
) -> Optional[Dict[str, Any]]:
    """Execute Stage 1 deterministic filtering (0 LLM calls, target <5ms).

    Returns a partial processed_emails dict if resolved in Stage 1, else ``None``.
    """
    t0 = time.perf_counter()
    rules = await store.get_cached_sender_rules(user_id)
    matched = _match_sender_rule(email.sender, rules)

    if matched:
        action = matched["action"]
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        if action == "vip":
            return {
                "stage_resolved": "stage1",
                "bucket": "urgent",
                "confidence": 1.0,
                "summary": f"VIP sender rule matched: {email.subject}",
                "reason": f"Matched sender_rule ({matched['pattern_type']}={matched['pattern']} → vip).",
                "llm_provider": None,
                "latency_ms": latency_ms,
                "gmail_action": "left_in_inbox",
            }
        return {
            "stage_resolved": "stage1",
            "bucket": "useless",
            "confidence": 1.0,
            "summary": f"Muted sender rule matched: {email.subject}",
            "reason": f"Matched sender_rule ({matched['pattern_type']}={matched['pattern']} → mute).",
            "llm_provider": None,
            "latency_ms": latency_ms,
            "gmail_action": "archived_ai_filtered",
        }

    bulk_reason = _check_bulk_headers(email.headers)
    if bulk_reason:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return {
            "stage_resolved": "stage1",
            "bucket": "useless",
            "confidence": 0.97,
            "summary": f"Bulk automated email filtered: {email.subject}",
            "reason": bulk_reason,
            "llm_provider": None,
            "latency_ms": latency_ms,
            "gmail_action": "archived_ai_filtered",
        }

    return None


async def process_email_pipeline(
    email: EmailPayload,
    user: Dict[str, Any],
    job_id: Optional[str],
    store: Any,
    llm_router: LLMRouter,
    settings: Settings,
    gmail_client: Optional[GmailClient] = None,
    telegram_notifier: Optional[TelegramNotifier] = None,
) -> Dict[str, Any]:
    """Run Stage 1 → Stage 2 → Safe Action → Persist → Telegram Alert."""
    user_id = user["id"]
    snippet = email.snippet or strip_html_and_hidden(email.body_html or email.body_text)[:180]

    # 1. Stage 1 deterministic filter (0 LLM cost)
    outcome = await run_stage1_filter(email, user_id=user_id, store=store)

    # 2. Stage 2 prompt-injection-safe LLM triage
    if outcome is None:
        raw_body = email.body_html or email.body_text or email.snippet
        prompts = build_triage_prompts(
            sender=email.sender,
            subject=email.subject,
            body=raw_body,
            interests_prompt=user.get("interests_prompt", ""),
        )
        router_result = await llm_router.classify(
            system_prompt=prompts["system"],
            user_prompt=prompts["user"],
        )
        decision = router_result.decision

        # Safety Rule: NEVER delete. Only archive AI/Filtered when useless + confidence >= 0.80.
        if decision.bucket == "useless":
            if decision.confidence >= settings.classification_archive_threshold:
                stored_bucket = "useless"
                gmail_action = "archived_ai_filtered"
            else:
                stored_bucket = "uncertain"
                gmail_action = "left_in_inbox"
        elif not router_result.valid_json:
            stored_bucket = "uncertain"
            gmail_action = "left_in_inbox"
        else:
            stored_bucket = decision.bucket
            gmail_action = "left_in_inbox"

        outcome = {
            "stage_resolved": "stage2",
            "bucket": stored_bucket,
            "confidence": decision.confidence,
            "summary": decision.summary,
            "reason": decision.reason,
            "llm_provider": router_result.provider,
            "latency_ms": router_result.latency_ms,
            "gmail_action": gmail_action,
        }

    # 3. Apply safe Gmail label-only modification (NEVER messages.delete)
    if outcome["gmail_action"] == "archived_ai_filtered" and gmail_client is not None:
        await gmail_client.archive_with_ai_filtered_label(email.gmail_message_id)

    # 4. Persist processed_emails record
    saved = await store.save_processed_email(
        {
            "user_id": user_id,
            "job_id": job_id,
            "gmail_message_id": email.gmail_message_id,
            "sender": email.sender,
            "subject": email.subject,
            "snippet": snippet,
            **outcome,
        }
    )

    # 5. Dispatch Telegram alert for urgent and interesting emails
    if (
        telegram_notifier is not None
        and saved["bucket"] in ("urgent", "interesting")
    ):
        await telegram_notifier.send_triage_alert(
            chat_id=user.get("telegram_chat_id"),
            gmail_message_id=saved["gmail_message_id"],
            sender=saved["sender"],
            subject=saved["subject"],
            bucket=saved["bucket"],
            confidence=saved["confidence"],
            summary=saved["summary"],
        )

    return saved
