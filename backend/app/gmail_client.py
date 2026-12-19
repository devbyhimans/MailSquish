"""Gmail REST API client using httpx.

HARD SAFETY RULE:
This module NEVER calls ``messages.delete`` or permanently deletes any user email.
It only reads history/messages, renews watches, and applies labels / removes INBOX
via ``messages.modify``.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.schemas import EmailPayload

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
AI_FILTERED_LABEL = "AI/Filtered"


class GmailInvalidGrantError(Exception):
    """Permanent OAuth error (revoked/expired refresh token). Moves job directly to DLQ."""


class GmailAPIError(Exception):
    """Transient or unexpected Gmail API failure."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"Gmail API HTTP {status_code}: {message}")
        self.status_code = status_code
        self.message = message


def _extract_body_from_payload(payload: Dict[str, Any]) -> Tuple[str, str]:
    """Recursively extract (body_html, body_text) from a Gmail message payload."""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")
    html_parts: List[str] = []
    text_parts: List[str] = []

    if body_data:
        padded = body_data + "=" * (-len(body_data) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("utf-8")).decode(
            "utf-8", errors="replace"
        )
        if "html" in mime_type:
            html_parts.append(decoded)
        else:
            text_parts.append(decoded)

    for part in payload.get("parts", []) or []:
        ph, pt = _extract_body_from_payload(part)
        if ph:
            html_parts.append(ph)
        if pt:
            text_parts.append(pt)

    return "\n".join(html_parts).strip(), "\n".join(text_parts).strip()


class GmailClient:
    """Async Gmail REST API client with stale-cursor recovery and safe label-only actions."""

    def __init__(
        self,
        access_token: str,
        http_client: Optional[httpx.AsyncClient] = None,
        timeout: float = 10.0,
    ) -> None:
        self.access_token = access_token
        self._client = http_client
        self._owns_client = http_client is None
        self._timeout = timeout

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def _check_invalid_grant(resp: httpx.Response) -> None:
        if resp.status_code == 401:
            body = resp.text.lower()
            if "invalid_grant" in body or "token has been expired or revoked" in body:
                raise GmailInvalidGrantError(f"OAuth invalid_grant: {resp.text[:200]}")

    async def fetch_incremental_message_ids(
        self, start_history_id: Optional[str], fallback_history_id: Optional[str] = None
    ) -> Tuple[List[str], str, bool]:
        """Fetch new message IDs via ``history.list`` with automatic HTTP 404 recovery.

        Returns ``(message_ids, new_history_id, used_fallback)``.
        On HTTP 404 (stale cursor), recovers via ``messages.list(q="newer_than:1d", maxResults=25)``
        and resets the cursor to the latest history ID returned.
        """
        client = await self._get_client()

        if start_history_id:
            resp = await client.get(
                f"{GMAIL_API_BASE}/history",
                headers=self._headers(),
                params={
                    "startHistoryId": start_history_id,
                    "historyTypes": "messageAdded",
                    "maxResults": 100,
                },
            )
            self._check_invalid_grant(resp)

            if resp.status_code == 200:
                data = resp.json()
                ids: List[str] = []
                seen = set()
                for record in data.get("history", []) or []:
                    for added in record.get("messagesAdded", []) or []:
                        mid = added.get("message", {}).get("id")
                        if mid and mid not in seen:
                            seen.add(mid)
                            ids.append(mid)
                new_cursor = str(
                    data.get("historyId") or fallback_history_id or start_history_id
                )
                return ids, new_cursor, False

            if resp.status_code != 404:
                raise GmailAPIError(resp.status_code, resp.text[:300])

        # Fallback recovery for missing cursor or HTTP 404 stale historyId
        list_resp = await client.get(
            f"{GMAIL_API_BASE}/messages",
            headers=self._headers(),
            params={"q": "newer_than:1d", "maxResults": 25},
        )
        self._check_invalid_grant(list_resp)
        if list_resp.status_code != 200:
            raise GmailAPIError(list_resp.status_code, list_resp.text[:300])

        list_data = list_resp.json()
        message_ids = [
            m["id"] for m in list_data.get("messages", []) or [] if m.get("id")
        ]

        # Fetch profile to obtain the freshest historyId cursor
        new_cursor = str(fallback_history_id or start_history_id or "1")
        prof_resp = await client.get(f"{GMAIL_API_BASE}/profile", headers=self._headers())
        if prof_resp.status_code == 200:
            prof_hid = prof_resp.json().get("historyId")
            if prof_hid:
                new_cursor = str(prof_hid)

        return message_ids, new_cursor, True

    async def get_message(self, gmail_message_id: str) -> EmailPayload:
        """Fetch and normalize a single Gmail message."""
        client = await self._get_client()
        resp = await client.get(
            f"{GMAIL_API_BASE}/messages/{gmail_message_id}",
            headers=self._headers(),
            params={"format": "full"},
        )
        self._check_invalid_grant(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])

        data = resp.json()
        payload = data.get("payload", {})
        headers_list = payload.get("headers", []) or []
        headers: Dict[str, str] = {
            h["name"]: h["value"] for h in headers_list if h.get("name") and h.get("value")
        }
        headers_lower = {k.lower(): v for k, v in headers.items()}
        body_html, body_text = _extract_body_from_payload(payload)

        return EmailPayload(
            gmail_message_id=gmail_message_id,
            sender=headers_lower.get("from", "unknown@example.com"),
            subject=headers_lower.get("subject", "(No Subject)"),
            body_html=body_html,
            body_text=body_text,
            snippet=data.get("snippet", ""),
            headers=headers,
            history_id=str(data.get("historyId")) if data.get("historyId") else None,
        )

    async def ensure_label(self, label_name: str = AI_FILTERED_LABEL) -> str:
        """Get or create a Gmail label ID for ``AI/Filtered``."""
        client = await self._get_client()
        resp = await client.get(f"{GMAIL_API_BASE}/labels", headers=self._headers())
        self._check_invalid_grant(resp)
        if resp.status_code == 200:
            for lbl in resp.json().get("labels", []) or []:
                if lbl.get("name") == label_name:
                    return str(lbl["id"])

        create_resp = await client.post(
            f"{GMAIL_API_BASE}/labels",
            headers=self._headers(),
            json={
                "name": label_name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        )
        self._check_invalid_grant(create_resp)
        if create_resp.status_code in (200, 201):
            return str(create_resp.json()["id"])
        raise GmailAPIError(create_resp.status_code, create_resp.text[:300])

    async def archive_with_ai_filtered_label(self, gmail_message_id: str) -> str:
        """Safely apply ``AI/Filtered`` label and remove ``INBOX`` via ``messages.modify``.

        NEVER deletes messages permanently.
        """
        label_id = await self.ensure_label(AI_FILTERED_LABEL)
        client = await self._get_client()
        resp = await client.post(
            f"{GMAIL_API_BASE}/messages/{gmail_message_id}/modify",
            headers=self._headers(),
            json={"addLabelIds": [label_id], "removeLabelIds": ["INBOX"]},
        )
        self._check_invalid_grant(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        return "archived_ai_filtered"

    async def renew_watch(self, topic_name: str) -> Tuple[str, datetime]:
        """Renew Gmail Pub/Sub watch subscription via ``users.watch``."""
        client = await self._get_client()
        resp = await client.post(
            f"{GMAIL_API_BASE}/watch",
            headers=self._headers(),
            json={"topicName": topic_name, "labelIds": ["INBOX"]},
        )
        self._check_invalid_grant(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        data = resp.json()
        history_id = str(data.get("historyId", "1"))
        exp_ms = data.get("expiration")
        if exp_ms:
            expires_at = datetime.fromtimestamp(int(exp_ms) / 1000.0, tz=timezone.utc)
        else:
            expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        return history_id, expires_at
