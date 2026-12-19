"""Telegram Bot notifier and closed feedback loop callback handler."""

from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from app.config import Settings
from app.db import extract_email_and_domain

TELEGRAM_API_BASE = "https://api.telegram.org"


def build_alert_payload(
    chat_id: str,
    gmail_message_id: str,
    sender: str,
    subject: str,
    bucket: str,
    confidence: float,
    summary: str,
) -> Dict[str, Any]:
    """Build a Telegram ``sendMessage`` payload with the 3 required inline feedback buttons."""
    badge = "URGENT" if bucket == "urgent" else "INTERESTING"
    text = (
        f"*{badge}* ({int(round(confidence * 100))}%)\n"
        f"*From:* {sender}\n"
        f"*Subject:* {subject}\n\n"
        f"{summary}"
    )
    return {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "reply_markup": {
            "inline_keyboard": [
                [
                    {"text": "Always VIP", "callback_data": f"fb:vip:{gmail_message_id}"},
                    {"text": "Mute Sender", "callback_data": f"fb:mute:{gmail_message_id}"},
                ],
                [
                    {"text": "Wrong Bucket", "callback_data": f"fb:wrong:{gmail_message_id}"},
                ],
            ]
        },
    }


class TelegramNotifier:
    """Async Telegram Bot API alert dispatcher."""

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

    async def send_triage_alert(
        self,
        chat_id: Optional[str],
        gmail_message_id: str,
        sender: str,
        subject: str,
        bucket: str,
        confidence: float,
        summary: str,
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
        )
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


async def handle_telegram_callback(
    callback_data: str,
    store: Any,
) -> Dict[str, Any]:
    """Process inline button callbacks: ``fb:vip:{msg_id}``, ``fb:mute:{msg_id}``, ``fb:wrong:{msg_id}``.

    Upserts ``sender_rules``, invalidates Redis rule cache, and sets ``processed_emails.user_override``.
    """
    parts = callback_data.strip().split(":", 2)
    if len(parts) != 3 or parts[0] != "fb":
        return {"ok": False, "error": "Invalid callback_data format"}

    action, gmail_message_id = parts[1].lower(), parts[2]
    if action not in ("vip", "mute", "wrong"):
        return {"ok": False, "error": f"Unknown feedback action: {action}"}

    processed = await store.get_processed_by_message_id(gmail_message_id)
    if not processed:
        return {"ok": False, "error": f"Processed email not found: {gmail_message_id}"}

    user_id = processed["user_id"]
    sender_email, _ = extract_email_and_domain(processed["sender"])

    rule = None
    if action in ("vip", "mute"):
        rule = await store.upsert_sender_rule(
            user_id=user_id,
            pattern=sender_email,
            pattern_type="email",
            action=action,
        )
    else:
        await store.invalidate_rules_cache(user_id)

    updated = await store.set_user_override(
        user_id=user_id,
        gmail_message_id=gmail_message_id,
        override=action,
    )
    return {
        "ok": True,
        "action": action,
        "gmail_message_id": gmail_message_id,
        "sender_pattern": sender_email,
        "rule": rule,
        "processed_email": updated,
    }
