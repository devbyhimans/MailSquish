"""Human-first Telegram alerts, Daily Brief dispatcher, and closed feedback loop."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from app.config import Settings
from app.db import extract_email_and_domain

TELEGRAM_API_BASE = "https://api.telegram.org"


def _escape_md(value: str) -> str:
    """Escape minimal Markdown characters so dynamic subjects/senders never break Telegram parsing."""
    return str(value or "").replace("*", "").replace("_", " ").replace("`", "")


def _sender_display(sender: str) -> str:
    s = str(sender or "").strip()
    if "<" in s:
        name = s.split("<", 1)[0].strip().strip('"')
        if name:
            return name
    return s


def build_alert_payload(
    chat_id: str,
    gmail_message_id: str,
    sender: str,
    subject: str,
    bucket: str,
    confidence: float,
    summary: str,
    summary_bullets: Optional[List[str]] = None,
    action_needed: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a calm, human-first Telegram instant alert with Gmail link & feedback buttons."""
    del confidence  # Never show raw confidence percentages to end users
    heading = "Important Email" if bucket == "urgent" else "Inbox Update"
    clean_sender = _escape_md(_sender_display(sender))
    clean_subject = _escape_md(subject)

    lines = [
        f"*{heading}*",
        f"From: {clean_sender}",
        f"Subject: {clean_subject}",
        "",
    ]

    bullets = [str(b).strip() for b in (summary_bullets or []) if str(b).strip()][:2]
    if bullets:
        for b in bullets:
            lines.append(f"• {_escape_md(b)}")
    else:
        lines.append(_escape_md(summary))

    if action_needed:
        lines.append("")
        lines.append(f"Action needed: *{_escape_md(action_needed)}*")

    gmail_url = f"https://mail.google.com/mail/u/0/#all/{gmail_message_id}"
    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "parse_mode": "Markdown",
        "reply_markup": {
            "inline_keyboard": [
                [{"text": "Open in Gmail", "url": gmail_url}],
                [
                    {"text": "Not Important", "callback_data": f"fb:not_imp:{gmail_message_id}"},
                    {"text": "Always Skip Sender", "callback_data": f"fb:skip:{gmail_message_id}"},
                ],
            ]
        },
    }


def build_daily_digest_payload(
    chat_id: str,
    updates: List[Dict[str, Any]],
    cleaned_count: int,
) -> Dict[str, Any]:
    """Build a concise, calm Daily Brief message summarizing Updates and Cleaned mail count."""
    lines = ["*Your Daily Brief*", ""]
    if updates:
        lines.append(f"*Updates ({len(updates)})*")
        for item in updates[:10]:
            sender = _escape_md(_sender_display(item.get("sender", "")))
            subject = _escape_md(item.get("subject", ""))
            bullets = item.get("summary_bullets") or []
            headline = _escape_md(bullets[0] if bullets else item.get("summary", ""))
            action = item.get("action_needed")
            line = f"• *{sender}* — {subject}"
            if headline and headline.lower() != subject.lower():
                line += f"\n  {headline}"
            if action:
                line += f" ({_escape_md(action)})"
            lines.append(line)
        if len(updates) > 10:
            lines.append(f"…and {len(updates) - 10} more in MailSquish.")
        lines.append("")
    else:
        lines.append("No new updates needed your attention today.")
        lines.append("")

    if cleaned_count > 0:
        word = "email was" if cleaned_count == 1 else "emails were"
        lines.append(
            f"{cleaned_count} low-priority {word} kept safely in *MailSquish/Cleaned* (never deleted)."
        )

    return {
        "chat_id": chat_id,
        "text": "\n".join(lines),
        "parse_mode": "Markdown",
    }


class TelegramNotifier:
    """Async Telegram Bot API alert & Daily Brief dispatcher."""

    def __init__(
        self,
        settings: Settings,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.bot_token = settings.telegram_bot_token
        self.default_chat_id = settings.telegram_default_chat_id
        self._http_client = http_client

    def is_configured(self) -> bool:
        return bool(self.bot_token)

    async def _post_message(self, payload: Dict[str, Any]) -> bool:
        url = f"{TELEGRAM_API_BASE}/bot{self.bot_token}/sendMessage"
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=8.0)
        try:
            resp = await client.post(url, json=payload)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False
        finally:
            if owns_client:
                await client.aclose()

    async def send_triage_alert(
        self,
        chat_id: Optional[str],
        gmail_message_id: str,
        sender: str,
        subject: str,
        bucket: str,
        confidence: float,
        summary: str,
        summary_bullets: Optional[List[str]] = None,
        action_needed: Optional[str] = None,
    ) -> bool:
        target_chat = chat_id or self.default_chat_id
        if not self.is_configured() or not target_chat:
            return False

        payload = build_alert_payload(
            chat_id=target_chat,
            gmail_message_id=gmail_message_id,
            sender=sender,
            subject=subject,
            bucket=bucket,
            confidence=confidence,
            summary=summary,
            summary_bullets=summary_bullets,
            action_needed=action_needed,
        )
        return await self._post_message(payload)

    async def send_daily_digest(
        self,
        chat_id: Optional[str],
        updates: List[Dict[str, Any]],
        cleaned_count: int,
    ) -> bool:
        target_chat = chat_id or self.default_chat_id
        if not self.is_configured() or not target_chat:
            return False
        payload = build_daily_digest_payload(
            chat_id=target_chat,
            updates=updates,
            cleaned_count=cleaned_count,
        )
        return await self._post_message(payload)


async def handle_telegram_callback(
    callback_data: str,
    store: Any,
    chat_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Process inline button callbacks with strict ``chat_id`` -> ``user_id`` ownership verification.

    Supports:
    - New: ``fb:not_imp:{msg_id}``, ``fb:skip:{msg_id}``
    - Legacy: ``fb:vip:{msg_id}``, ``fb:mute:{msg_id}``, ``fb:wrong:{msg_id}``
    """
    if chat_id is None or not str(chat_id).strip():
        return {"ok": False, "error": "unauthorized"}

    owner = await store.get_user_by_telegram_chat_id(str(chat_id))
    if not owner:
        return {"ok": False, "error": "unauthorized"}

    parts = callback_data.strip().split(":", 2)
    if len(parts) != 3 or parts[0] != "fb":
        return {"ok": False, "error": "Invalid callback_data format"}

    action, gmail_message_id = parts[1].lower(), parts[2]
    if action not in ("vip", "mute", "wrong", "not_imp", "skip"):
        return {"ok": False, "error": f"Unknown feedback action: {action}"}

    # Scope strictly to the verified Telegram owner's user_id (never global lookup)
    processed = await store.get_processed_by_message_id(
        gmail_message_id, user_id=owner["id"]
    )
    if not processed:
        return {"ok": False, "error": "unauthorized"}

    user_id = owner["id"]
    sender_email, _ = extract_email_and_domain(processed["sender"])

    rule = None
    override_value = action
    if action == "vip":
        rule = await store.upsert_sender_rule(
            user_id=user_id,
            pattern=sender_email,
            pattern_type="email",
            action="super_important",
        )
    elif action in ("mute", "skip"):
        rule = await store.upsert_sender_rule(
            user_id=user_id,
            pattern=sender_email,
            pattern_type="email",
            action="always_skip",
        )
        override_value = "always_skip" if action == "skip" else "mute"
    elif action == "not_imp":
        rule = await store.upsert_sender_rule(
            user_id=user_id,
            pattern=sender_email,
            pattern_type="email",
            action="daily_summary",
        )
        override_value = "daily_summary"
    else:
        # legacy "wrong"
        await store.invalidate_rules_cache(user_id)

    updated = await store.set_user_override(
        user_id=user_id,
        gmail_message_id=gmail_message_id,
        override=override_value,
    )
    return {
        "ok": True,
        "action": action,
        "gmail_message_id": gmail_message_id,
        "sender_pattern": sender_email,
        "rule": rule,
        "processed_email": updated,
    }
