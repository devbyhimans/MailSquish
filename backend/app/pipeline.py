"""Product V2 email triage pipeline: Pause -> 4-tier Rules -> Work Domain -> Keywords -> LLM -> Safe Mode & Quiet Hours."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import Settings
from app.db import DEFAULT_CATEGORY_PREFS, extract_email_and_domain, normalize_rule_action
from app.gmail_client import GmailClient
from app.llm_router import LLMRouter
from app.sanitizer import build_triage_prompts, sanitize_email_text, strip_html_and_hidden
from app.schemas import EmailPayload
from app.telegram import TelegramNotifier

logger = logging.getLogger("mailsquish.pipeline")

AUTOMATED_PREFIXES = (
    "noreply@",
    "no-reply@",
    "notifications@",
    "notification@",
    "mailer-daemon@",
    "alerts@",
    "do-not-reply@",
    "donotreply@",
)

# High-signal ATS / recruiting / coding-assessment domains that frequently carry List-Unsubscribe
HIGH_SIGNAL_SENDER_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workday.com",
    "myworkday.com",
    "smartrecruiters.com",
    "icims.com",
    "hackerrank.com",
    "codility.com",
    "github.com",
    "atlassian.net",
)

HIGH_SIGNAL_SUBJECT_TERMS = (
    "interview",
    "offer",
    "assessment",
    "otp",
    "verification code",
    "security alert",
    "sign-in",
    "flight",
    "boarding pass",
)


def _is_high_signal_email(
    email: EmailPayload, user: Optional[Dict[str, Any]] = None
) -> bool:
    _, sender_domain = extract_email_and_domain(email.sender)
    if any(
        sender_domain == d or sender_domain.endswith("." + d)
        for d in HIGH_SIGNAL_SENDER_DOMAINS
    ):
        return True
    subject_low = (email.subject or "").lower()
    if any(term in subject_low for term in HIGH_SIGNAL_SUBJECT_TERMS):
        return True
    if user is not None:
        work_domains = _parse_work_domains(user.get("work_domain"))
        if any(sender_domain == d or sender_domain.endswith("." + d) for d in work_domains):
            return True
        if _check_keyword_booster(
            email.subject or "", "", list(user.get("keyword_boosters") or [])
        ):
            return True
    return False


def _match_sender_rule(sender: str, rules: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Match a sender address against cached 4-tier sender_rules (exact email first, then domain)."""
    email_addr, domain = extract_email_and_domain(sender)
    domain_match: Optional[Dict[str, Any]] = None
    for rule in rules:
        pattern = str(rule.get("pattern", "")).strip().lower().lstrip("@")
        ptype = rule.get("pattern_type", "email")
        if ptype == "email" and email_addr == pattern:
            return rule
        if ptype == "domain":
            rule_domain = pattern.split("@", 1)[1] if "@" in pattern else pattern
            if domain == rule_domain or domain.endswith("." + rule_domain):
                if domain_match is None:
                    domain_match = rule
    return domain_match


def _check_bulk_headers(
    headers: Dict[str, str],
    email: Optional[EmailPayload] = None,
    user: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Check deterministic RFC bulk/automated headers WITHOUT blindly dropping ATS/high-signal mail."""
    lower = {k.lower(): str(v).strip().lower() for k, v in (headers or {}).items()}
    if email is not None and _is_high_signal_email(email, user):
        return None
    if lower.get("precedence") in ("bulk", "list", "junk"):
        return f"Marked as bulk automated mail ({lower['precedence']})."
    auto_submitted = lower.get("auto-submitted", "")
    if auto_submitted and auto_submitted != "no":
        return "This is an automated system notification."
    # List-Unsubscribe alone is passed as metadata to Stage 2 unless combined with bulk Precedence
    # (prevents false positives on recruiter ATS invites, Jira/GitHub alerts, and flight reminders).
    if lower.get("list-unsubscribe") and email is None:
        return "This came from a mailing list with an unsubscribe link."
    return None


def _headers_lower(headers: Dict[str, str]) -> Dict[str, str]:
    return {k.lower(): str(v) for k, v in (headers or {}).items()}


def _is_user_paused(user: Dict[str, Any], now_utc: Optional[datetime] = None) -> bool:
    if not user.get("is_active", True):
        return True
    paused_until = user.get("paused_until")
    if paused_until is None:
        return False
    if isinstance(paused_until, str):
        try:
            paused_until = datetime.fromisoformat(paused_until.replace("Z", "+00:00"))
        except ValueError:
            return False
    if paused_until.tzinfo is None:
        paused_until = paused_until.replace(tzinfo=timezone.utc)
    now = now_utc or datetime.now(timezone.utc)
    return paused_until > now


def is_in_quiet_hours(user: Dict[str, Any], now_utc: Optional[datetime] = None) -> bool:
    """Return True if current local time for ``user`` falls inside [quiet_start_hour, quiet_end_hour)."""
    if not user.get("quiet_hours_enabled", False):
        return False
    tz_name = str(user.get("user_timezone") or "Asia/Kolkata")
    try:
        tz: Any = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone.utc

    start_h = int(user.get("quiet_start_hour", 23)) % 24
    end_h = int(user.get("quiet_end_hour", 8)) % 24
    if start_h == end_h:
        return False

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local_hour = now.astimezone(tz).hour

    if start_h < end_h:
        return start_h <= local_hour < end_h
    # Wrap-around window (e.g., 23 -> 8)
    return local_hour >= start_h or local_hour < end_h


def _check_keyword_booster(
    subject: str, body_text: str, keywords: List[str]
) -> Optional[str]:
    if not keywords:
        return None
    haystack = f"{subject}\n{body_text}".lower()
    for kw in keywords:
        clean = str(kw).strip()
        if clean and clean.lower() in haystack:
            return clean
    return None


def _parse_work_domains(raw: Any) -> List[str]:
    if not raw:
        return []
    parts = raw if isinstance(raw, list) else str(raw).replace(";", ",").split(",")
    domains: List[str] = []
    seen = set()
    for item in parts:
        d = str(item).strip().lower().lstrip("@")
        if "@" in d:
            d = d.split("@", 1)[1].strip()
        if d and d not in seen:
            seen.add(d)
            domains.append(d)
    return domains


def _check_work_domain(
    email: EmailPayload,
    user: Dict[str, Any],
) -> Optional[Tuple[str, str]]:
    """Classify sender matching any domain in ``user.work_domain`` (comma-separated).

    Returns ``("automated", reason)``, ``("cc_only", reason)``, ``("direct", reason)``, or ``None``.
    """
    work_domains = _parse_work_domains(user.get("work_domain"))
    if not work_domains:
        return None
    sender_email, sender_domain = extract_email_and_domain(email.sender)
    matched_domain = next(
        (d for d in work_domains if sender_domain == d or sender_domain.endswith("." + d)),
        None,
    )
    if matched_domain is None:
        return None

    if any(sender_email.startswith(prefix) for prefix in AUTOMATED_PREFIXES):
        return ("automated", f"Automated notification from {matched_domain}.")

    h = _headers_lower(email.headers)
    user_email = str(user.get("email") or "").strip().lower()
    to_val = h.get("to", "").lower()
    cc_val = h.get("cc", "").lower()
    if user_email and cc_val and user_email in cc_val and user_email not in to_val:
        return ("cc_only", f"You were CC'd on a message from {matched_domain}.")

    return ("direct", f"Direct message from a colleague at {matched_domain}.")


def _cleaned_gmail_action(user: Dict[str, Any]) -> str:
    """Return the Safe Mode or Auto-Clean Gmail action string."""
    return "labeled_safe_mode" if user.get("safe_mode", True) else "moved_to_cleaned"


async def run_stage1_filter(
    email: EmailPayload,
    user_id: str,
    store: Any,
    user: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Execute Stage 1 deterministic filtering (0 LLM calls, target <5ms).

    Returns a partial processed_emails dict if resolved in Stage 1, else ``None``.
    """
    t0 = time.perf_counter()
    rules = await store.get_cached_sender_rules(user_id)
    matched = _match_sender_rule(email.sender, rules)
    safe_mode = bool(user.get("safe_mode", True)) if user is not None else True
    clean_action = "labeled_safe_mode" if safe_mode else "moved_to_cleaned"

    if matched:
        action = normalize_rule_action(matched["action"])
        label_note = matched.get("label") or matched["pattern"]
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        if action == "super_important":
            return {
                "stage_resolved": "stage1",
                "bucket": "urgent",
                "confidence": 1.0,
                "summary": f"From {label_note}: {email.subject}",
                "summary_bullets": [f"Marked Super Important in your Priorities ({label_note})."],
                "action_needed": None,
                "reason": f"Always prioritized because {matched['pattern']} is set to Super Important.",
                "llm_provider": None,
                "latency_ms": latency_ms,
                "gmail_action": "left_in_inbox",
                "_rule_action": "super_important",
                "_send_instant_alert": True,
                "_bypass_quiet_hours": True,
            }
        if action == "keep_inbox":
            return {
                "stage_resolved": "stage1",
                "bucket": "interesting",
                "confidence": 1.0,
                "summary": f"Kept in Inbox from {label_note}: {email.subject}",
                "summary_bullets": [f"Kept safely in your Inbox per your rule for {label_note}."],
                "action_needed": None,
                "reason": f"Always kept in Inbox because {matched['pattern']} is set to Keep in Inbox.",
                "llm_provider": None,
                "latency_ms": latency_ms,
                "gmail_action": "left_in_inbox",
                "_rule_action": "keep_inbox",
                "_send_instant_alert": False,
            }
        if action == "daily_summary":
            return {
                "stage_resolved": "stage1",
                "bucket": "interesting",
                "confidence": 1.0,
                "summary": f"Saved for Daily Brief: {email.subject}",
                "summary_bullets": [f"Grouped into your Daily Brief per your rule for {label_note}."],
                "action_needed": None,
                "reason": f"Scheduled for your Daily Brief because {matched['pattern']} is set to Daily Summary.",
                "llm_provider": None,
                "latency_ms": latency_ms,
                "gmail_action": clean_action,
                "included_in_digest": False,
                "_rule_action": "daily_summary",
                "_send_instant_alert": False,
            }
        # always_skip
        return {
            "stage_resolved": "stage1",
            "bucket": "useless",
            "confidence": 1.0,
            "summary": f"Skipped automatically: {email.subject}",
            "summary_bullets": [f"Moved out of the way per your rule for {label_note}."],
            "action_needed": None,
            "reason": f"Skipped automatically because {matched['pattern']} is set to Always Skip.",
            "llm_provider": None,
            "latency_ms": latency_ms,
            "gmail_action": clean_action,
            "_rule_action": "always_skip",
            "_send_instant_alert": False,
        }

    # Bulk header check (0 LLM cost, protects high-signal/ATS/recruiting mail)
    bulk_reason = _check_bulk_headers(email.headers, email=email, user=user)
    if bulk_reason:
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return {
            "stage_resolved": "stage1",
            "bucket": "useless",
            "confidence": 0.97,
            "summary": f"Newsletter or automated update: {email.subject}",
            "summary_bullets": ["Routine mailing list or bulk update."],
            "action_needed": None,
            "reason": bulk_reason,
            "llm_provider": None,
            "latency_ms": latency_ms,
            "gmail_action": clean_action,
            "_send_instant_alert": False,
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
    dry_run: bool = False,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Run Product V2 triage pipeline: Pause -> Rules -> Work Domain -> Keywords -> LLM -> Safe Action -> Alert."""
    user_id = user["id"]
    raw_body = email.body_html or email.body_text or email.snippet
    # Offload HTML sanitization off the asyncio event loop so large emails never stall concurrent tasks
    clean_body = await asyncio.to_thread(sanitize_email_text, raw_body)
    snippet = email.snippet or (await asyncio.to_thread(strip_html_and_hidden, raw_body))[:180]
    safe_mode = bool(user.get("safe_mode", True))
    clean_action = "labeled_safe_mode" if safe_mode else "moved_to_cleaned"
    category_prefs: Dict[str, str] = {
        **DEFAULT_CATEGORY_PREFS,
        **(user.get("category_prefs") or {}),
    }

    # 1. Pause Check — leave completely untouched when paused
    if not dry_run and _is_user_paused(user, now_utc=now_utc):
        saved = await store.save_processed_email(
            {
                "user_id": user_id,
                "job_id": job_id,
                "gmail_message_id": email.gmail_message_id,
                "sender": email.sender,
                "subject": email.subject,
                "snippet": snippet,
                "stage_resolved": "stage1",
                "bucket": "interesting",
                "confidence": 1.0,
                "summary": f"Left untouched while paused: {email.subject}",
                "summary_bullets": ["MailSquish is paused, so no label or alert was applied."],
                "action_needed": None,
                "reason": "Protection was paused when this email arrived.",
                "llm_provider": None,
                "latency_ms": 0,
                "gmail_action": "left_in_inbox",
                "included_in_digest": False,
                "deferred_alert": False,
            }
        )
        return saved

    # 2. Check People & Companies rules first (exact email -> domain)
    rules = await store.get_cached_sender_rules(user_id)
    matched_rule = _match_sender_rule(email.sender, rules)
    matched_action = normalize_rule_action(matched_rule["action"]) if matched_rule else None

    # Keyword / subject boosters (evaluated for Keep in Inbox, Work Domain, and general mail)
    boosted_keyword = _check_keyword_booster(
        email.subject, clean_body, list(user.get("keyword_boosters") or [])
    )

    outcome: Optional[Dict[str, Any]] = None
    send_instant_alert = False
    bypass_quiet_hours = False
    force_urgent_reason: Optional[str] = None
    work_match: Optional[Tuple[str, str]] = None

    if matched_rule is not None:
        # keep_inbox + matching keyword booster gets promoted to LLM summary + Important
        if matched_action == "keep_inbox" and boosted_keyword:
            force_urgent_reason = f"Matched your priority keyword \"{boosted_keyword}\"."
        else:
            outcome = await run_stage1_filter(email, user_id=user_id, store=store, user=user)
            if outcome is not None:
                send_instant_alert = bool(outcome.pop("_send_instant_alert", False))
                bypass_quiet_hours = bool(outcome.pop("_bypass_quiet_hours", False))
                outcome.pop("_rule_action", None)
    else:
        # 3. Work / College Domain Intelligence
        work_match = _check_work_domain(email, user)
        if work_match is not None:
            w_kind, w_reason = work_match
            if w_kind in ("automated", "cc_only") and not boosted_keyword:
                outcome = {
                    "stage_resolved": "stage1",
                    "bucket": "interesting",
                    "confidence": 0.90,
                    "summary": f"{'Automated work update' if w_kind == 'automated' else 'CC update'}: {email.subject}",
                    "summary_bullets": [snippet[:160]] if snippet else [w_reason],
                    "action_needed": None,
                    "reason": w_reason,
                    "llm_provider": None,
                    "latency_ms": 1,
                    "gmail_action": clean_action if w_kind == "automated" else "left_in_inbox",
                    "included_in_digest": False,
                }
                send_instant_alert = False
            elif w_kind == "direct":
                force_urgent_reason = w_reason

        # 4. Keyword Booster promotion (if not already resolved)
        if outcome is None and boosted_keyword and force_urgent_reason is None:
            force_urgent_reason = f"Matched your priority keyword \"{boosted_keyword}\"."

        # 5. Bulk header deterministic pre-filter (only if not boosted / direct work colleague)
        if outcome is None and force_urgent_reason is None:
            outcome = await run_stage1_filter(email, user_id=user_id, store=store, user=user)
            if outcome is not None:
                send_instant_alert = bool(outcome.pop("_send_instant_alert", False))
                bypass_quiet_hours = bool(outcome.pop("_bypass_quiet_hours", False))
                outcome.pop("_rule_action", None)

    # 6. Stage 2 Category-Guided LLM Classification
    if outcome is None:
        headers_low = _headers_lower(email.headers)
        has_unsub = bool(headers_low.get("list-unsubscribe"))
        prompts = await asyncio.to_thread(
            build_triage_prompts,
            sender=email.sender,
            subject=email.subject,
            body=raw_body,
            interests_prompt=user.get("interests_prompt", ""),
            category_prefs=category_prefs,
            to_header=headers_low.get("to", ""),
            cc_header=headers_low.get("cc", ""),
            has_list_unsubscribe=has_unsub,
        )
        router_result = await llm_router.classify(
            system_prompt=prompts["system"],
            user_prompt=prompts["user"],
        )
        decision = router_result.decision
        bullets = list(decision.summary_bullets or [])
        if not bullets and decision.summary:
            bullets = [decision.summary]

        # Enforce keyword booster or direct work colleague promotion
        if force_urgent_reason:
            stored_bucket = "urgent"
            gmail_action = "left_in_inbox"
            send_instant_alert = True
            reason_text = force_urgent_reason
        elif not router_result.valid_json:
            stored_bucket = "uncertain"
            gmail_action = "left_in_inbox"
            send_instant_alert = False
            reason_text = decision.reason
        else:
            # Honor structured category preference deterministically
            cat_pref = category_prefs.get(decision.category, "instant")
            if cat_pref == "auto_skip" and decision.bucket != "urgent":
                stored_bucket = "useless"
                gmail_action = clean_action
                send_instant_alert = False
                reason_text = f"Grouped under {decision.category.title()} (set to Auto-Skip)."
            elif cat_pref == "daily_summary" and decision.bucket != "urgent":
                stored_bucket = "interesting"
                gmail_action = clean_action
                send_instant_alert = False
                reason_text = f"Grouped under {decision.category.title()} (set to Daily Summary)."
            elif decision.bucket == "useless":
                if decision.confidence >= settings.classification_archive_threshold:
                    stored_bucket = "useless"
                    gmail_action = clean_action
                else:
                    stored_bucket = "uncertain"
                    gmail_action = "left_in_inbox"
                send_instant_alert = False
                reason_text = decision.reason
            else:
                stored_bucket = decision.bucket
                gmail_action = "left_in_inbox"
                send_instant_alert = stored_bucket == "urgent"
                reason_text = decision.reason

        outcome = {
            "stage_resolved": "stage2",
            "bucket": stored_bucket,
            "confidence": decision.confidence,
            "summary": decision.summary,
            "summary_bullets": bullets[:2],
            "action_needed": decision.action_needed,
            "reason": reason_text,
            "llm_provider": router_result.provider,
            "latency_ms": router_result.latency_ms,
            "gmail_action": gmail_action,
            "included_in_digest": False,
        }

    # Ensure summary_bullets has a sensible fallback
    if not outcome.get("summary_bullets") and outcome.get("summary"):
        outcome["summary_bullets"] = [outcome["summary"]]

    # Quiet Hours evaluation (only affects real alert dispatch)
    deferred_alert = False
    if send_instant_alert and not bypass_quiet_hours and is_in_quiet_hours(user, now_utc=now_utc):
        deferred_alert = True
        send_instant_alert = False

    outcome["deferred_alert"] = deferred_alert

    # Dry-run preview returns decision without any DB write, Gmail label, or Telegram alert
    if dry_run:
        return {
            "gmail_message_id": email.gmail_message_id,
            "sender": email.sender,
            "subject": email.subject,
            "snippet": snippet,
            "bucket": outcome["bucket"],
            "summary": outcome["summary"],
            "summary_bullets": outcome.get("summary_bullets", []),
            "action_needed": outcome.get("action_needed"),
            "reason": outcome["reason"],
            "stage_resolved": outcome["stage_resolved"],
            "llm_provider": outcome.get("llm_provider"),
            "would_clean": outcome["gmail_action"] in ("labeled_safe_mode", "moved_to_cleaned", "archived_ai_filtered"),
            "safe_mode": safe_mode,
        }

    # 7. Apply safe Gmail label-only modification (NEVER messages.delete)
    if gmail_client is not None:
        if outcome["gmail_action"] == "labeled_safe_mode":
            await gmail_client.apply_cleaned_label_safe_mode(email.gmail_message_id)
        elif outcome["gmail_action"] in ("moved_to_cleaned", "archived_ai_filtered"):
            await gmail_client.move_to_cleaned(email.gmail_message_id)

    # 8. Persist processed_emails record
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

    # 9. Dispatch instant Telegram alert idempotently (ONLY for Important / Super Important emails)
    if (
        telegram_notifier is not None
        and send_instant_alert
        and saved["bucket"] == "urgent"
        and saved.get("telegram_sent_at") is None
    ):
        sent_ok = await telegram_notifier.send_triage_alert(
            chat_id=user.get("telegram_chat_id"),
            gmail_message_id=saved["gmail_message_id"],
            sender=saved["sender"],
            subject=saved["subject"],
            bucket=saved["bucket"],
            confidence=saved["confidence"],
            summary=saved["summary"],
            summary_bullets=saved.get("summary_bullets") or [],
            action_needed=saved.get("action_needed"),
        )
        if sent_ok:
            mark_fn = getattr(store, "mark_telegram_sent", None)
            if mark_fn is not None:
                await mark_fn(user_id, saved["gmail_message_id"])
            saved["telegram_sent_at"] = datetime.now(timezone.utc)

    return saved
