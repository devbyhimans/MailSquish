"""Gmail REST API client using httpx.

HARD SAFETY RULE:
This module NEVER calls ``messages.delete`` or permanently deletes any user email.
It only reads history/messages, renews watches, and applies labels / removes INBOX
via ``messages.modify``.
"""

from __future__ import annotations

import base64
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import Settings
from app.schemas import EmailPayload
from app.security import decrypt_token_dict, encrypt_token_dict

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
MAILSQUISH_CLEANED_LABEL = "MailSquish/Cleaned"
AI_FILTERED_LABEL = "AI/Filtered"  # legacy fallback label name


async def get_valid_access_token(
    user: Dict[str, Any],
    store: Any,
    settings: Settings,
    force_refresh: bool = False,
    http_client: Optional[httpx.AsyncClient] = None,
) -> str:
    """Decrypt a user's OAuth token bundle and refresh ``access_token`` if expired.

    When refreshed, re-encrypts the updated bundle with AES-256-GCM and persists it
    back to Postgres so subsequent calls reuse the fresh token.
    """
    enc = user.get("oauth_token_enc")
    if not enc:
        raise GmailInvalidGrantError("User has no stored OAuth token bundle")

    key = settings.resolved_encryption_key()
    tokens = decrypt_token_dict(bytes(enc), key)
    access_token = str(tokens.get("access_token", ""))
    refresh_token = tokens.get("refresh_token")
    expires_at = float(tokens.get("expires_at", 0.0) or 0.0)
    now = time.time()

    # Reuse token if not forced and not expiring within 60 seconds
    if (
        not force_refresh
        and access_token
        and expires_at > now + 60.0
    ):
        return access_token

    if not refresh_token:
        if access_token and not force_refresh:
            return access_token
        raise GmailInvalidGrantError("OAuth access token expired and no refresh_token stored")

    if not settings.google_client_id or not settings.google_client_secret:
        if access_token and not force_refresh:
            return access_token
        raise RuntimeError("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET required to refresh token")

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=10.0)
    try:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    finally:
        if owns_client:
            await client.aclose()

    if resp.status_code in (400, 401):
        body = resp.text.lower()
        if "invalid_grant" in body or "revoked" in body or "expired" in body:
            raise GmailInvalidGrantError(f"OAuth refresh failed (invalid_grant): {resp.text[:200]}")
        raise GmailAPIError(resp.status_code, resp.text[:300])
    if resp.status_code != 200:
        raise GmailAPIError(resp.status_code, resp.text[:300])

    refreshed = resp.json()
    new_access_token = str(refreshed.get("access_token", ""))
    if not new_access_token:
        raise GmailAPIError(502, "Google refresh response missing access_token")

    expires_in = int(refreshed.get("expires_in", 3600))
    updated_bundle: Dict[str, Any] = {
        **tokens,
        "access_token": new_access_token,
        "refresh_token": refreshed.get("refresh_token", refresh_token),
        "expires_at": time.time() + expires_in,
    }
    new_enc = encrypt_token_dict(updated_bundle, key)
    await store.update_user_oauth_token(user["id"], new_enc)
    user["oauth_token_enc"] = new_enc
    return new_access_token


class GmailInvalidGrantError(Exception):
    """Permanent OAuth error (revoked/expired refresh token). Moves job directly to DLQ."""


class GmailRateLimitError(Exception):
    """Retryable Gmail API quota/rate-limit error (HTTP 429 or 403 rateLimitExceeded)."""

    def __init__(self, status_code: int, message: str, retry_after_seconds: float = 60.0) -> None:
        super().__init__(f"Gmail rate limited (HTTP {status_code}): {message}")
        self.status_code = status_code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


class GmailAPIError(Exception):
    """Transient or unexpected Gmail API failure."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"Gmail API HTTP {status_code}: {message}")
        self.status_code = status_code
        self.message = message


def _parse_gmail_retry_after(resp: httpx.Response, default_seconds: float = 60.0) -> float:
    raw = resp.headers.get("Retry-After")
    if not raw:
        return default_seconds
    try:
        return max(1.0, float(raw))
    except ValueError:
        return default_seconds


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

    @staticmethod
    def _check_rate_limit(resp: httpx.Response) -> None:
        if resp.status_code == 429:
            raise GmailRateLimitError(
                429,
                resp.text[:200],
                retry_after_seconds=_parse_gmail_retry_after(resp),
            )
        if resp.status_code == 403 and (
            "ratelimitexceeded" in resp.text.lower()
            or "userratelimitexceeded" in resp.text.lower()
        ):
            raise GmailRateLimitError(
                403,
                resp.text[:200],
                retry_after_seconds=_parse_gmail_retry_after(resp),
            )

    async def fetch_incremental_message_ids(
        self,
        start_history_id: Optional[str],
        fallback_history_id: Optional[str] = None,
        max_pages: int = 20,
    ) -> Tuple[List[str], str, bool]:
        """Fetch new message IDs via paginated ``history.list`` with automatic HTTP 404 recovery.

        Returns ``(message_ids, new_history_id, used_fallback)``.
        Follows ``nextPageToken`` up to ``max_pages`` (default 20 pages / 2,000 history records).
        On HTTP 404 (stale cursor), recovers via ``messages.list(q="newer_than:1d", maxResults=25)``
        and resets the cursor to the latest history ID returned.
        """
        client = await self._get_client()

        if start_history_id:
            ids: List[str] = []
            seen = set()
            page_token: Optional[str] = None
            new_cursor = str(fallback_history_id or start_history_id)
            pages = 0

            while pages < max_pages:
                params: Dict[str, Any] = {
                    "startHistoryId": start_history_id,
                    "historyTypes": "messageAdded",
                    "maxResults": 100,
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await client.get(
                    f"{GMAIL_API_BASE}/history",
                    headers=self._headers(),
                    params=params,
                )
                self._check_invalid_grant(resp)
                self._check_rate_limit(resp)

                if resp.status_code == 404:
                    ids = []
                    break
                if resp.status_code != 200:
                    raise GmailAPIError(resp.status_code, resp.text[:300])

                data = resp.json()
                pages += 1
                for record in data.get("history", []) or []:
                    for added in record.get("messagesAdded", []) or []:
                        mid = added.get("message", {}).get("id")
                        if mid and mid not in seen:
                            seen.add(mid)
                            ids.append(mid)
                if data.get("historyId"):
                    new_cursor = str(data["historyId"])
                page_token = data.get("nextPageToken")
                if not page_token:
                    return ids, new_cursor, False
            else:
                return ids, new_cursor, False

        # Fallback recovery for missing cursor or HTTP 404 stale historyId
        list_resp = await client.get(
            f"{GMAIL_API_BASE}/messages",
            headers=self._headers(),
            params={"q": "newer_than:1d", "maxResults": 25},
        )
        self._check_invalid_grant(list_resp)
        self._check_rate_limit(list_resp)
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
        self._check_rate_limit(resp)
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

    async def ensure_label(self, label_name: str = MAILSQUISH_CLEANED_LABEL) -> str:
        """Get or create a Gmail label ID for ``MailSquish/Cleaned`` (reusing legacy label if requested)."""
        client = await self._get_client()
        resp = await client.get(f"{GMAIL_API_BASE}/labels", headers=self._headers())
        self._check_invalid_grant(resp)
        if resp.status_code == 200:
            labels = resp.json().get("labels", []) or []
            for lbl in labels:
                if lbl.get("name") == label_name:
                    return str(lbl["id"])
            # Gracefully recognize legacy AI/Filtered if MailSquish/Cleaned does not exist yet
            if label_name == MAILSQUISH_CLEANED_LABEL:
                for lbl in labels:
                    if lbl.get("name") == AI_FILTERED_LABEL:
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

    async def apply_cleaned_label_safe_mode(self, gmail_message_id: str) -> str:
        """Safe Mode: apply ``MailSquish/Cleaned`` label ONLY and keep message in ``INBOX``."""
        label_id = await self.ensure_label(MAILSQUISH_CLEANED_LABEL)
        client = await self._get_client()
        resp = await client.post(
            f"{GMAIL_API_BASE}/messages/{gmail_message_id}/modify",
            headers=self._headers(),
            json={"addLabelIds": [label_id]},
        )
        self._check_invalid_grant(resp)
        self._check_rate_limit(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        return "labeled_safe_mode"

    async def move_to_cleaned(self, gmail_message_id: str) -> str:
        """Auto-Clean: apply ``MailSquish/Cleaned`` label and remove ``INBOX``.

        NEVER deletes messages permanently.
        """
        label_id = await self.ensure_label(MAILSQUISH_CLEANED_LABEL)
        client = await self._get_client()
        resp = await client.post(
            f"{GMAIL_API_BASE}/messages/{gmail_message_id}/modify",
            headers=self._headers(),
            json={"addLabelIds": [label_id], "removeLabelIds": ["INBOX"]},
        )
        self._check_invalid_grant(resp)
        self._check_rate_limit(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        return "moved_to_cleaned"

    async def move_to_inbox(self, gmail_message_id: str) -> str:
        """Restore a message to ``INBOX`` and remove ``MailSquish/Cleaned`` / legacy label if present."""
        client = await self._get_client()
        remove_ids: List[str] = []
        lbl_resp = await client.get(f"{GMAIL_API_BASE}/labels", headers=self._headers())
        self._check_invalid_grant(lbl_resp)
        if lbl_resp.status_code == 200:
            for lbl in lbl_resp.json().get("labels", []) or []:
                if lbl.get("name") in (MAILSQUISH_CLEANED_LABEL, AI_FILTERED_LABEL):
                    remove_ids.append(str(lbl["id"]))
        body: Dict[str, Any] = {"addLabelIds": ["INBOX"]}
        if remove_ids:
            body["removeLabelIds"] = remove_ids
        resp = await client.post(
            f"{GMAIL_API_BASE}/messages/{gmail_message_id}/modify",
            headers=self._headers(),
            json=body,
        )
        self._check_invalid_grant(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        return "moved_to_inbox"

    async def archive_with_ai_filtered_label(self, gmail_message_id: str) -> str:
        """Backward-compatible wrapper delegating to ``move_to_cleaned``."""
        return await self.move_to_cleaned(gmail_message_id)

    async def list_recent_messages(self, max_results: int = 5) -> List[EmailPayload]:
        """Read-only fetch of the latest ``max_results`` INBOX messages for preview dry runs."""
        client = await self._get_client()
        resp = await client.get(
            f"{GMAIL_API_BASE}/messages",
            headers=self._headers(),
            params={"labelIds": "INBOX", "maxResults": max_results},
        )
        self._check_invalid_grant(resp)
        if resp.status_code != 200:
            raise GmailAPIError(resp.status_code, resp.text[:300])
        msg_refs = resp.json().get("messages", []) or []
        results: List[EmailPayload] = []
        for ref in msg_refs[:max_results]:
            mid = ref.get("id")
            if not mid:
                continue
            results.append(await self.get_message(mid))
        return results

    async def renew_watch(self, topic_name: str) -> Tuple[str, datetime]:
        """Renew Gmail Pub/Sub watch subscription via ``users.watch``."""
        client = await self._get_client()
        resp = await client.post(
            f"{GMAIL_API_BASE}/watch",
            headers=self._headers(),
            json={"topicName": topic_name, "labelIds": ["INBOX"]},
        )
        self._check_invalid_grant(resp)
        self._check_rate_limit(resp)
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
