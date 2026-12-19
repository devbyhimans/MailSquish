"""Security primitives: AES-256-GCM encryption, signed HttpOnly sessions, and Pub/Sub OIDC verification."""

from __future__ import annotations

import base64
import json
import os
import time
from typing import Any, Dict, Optional

import httpx
import jwt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import Settings

# Wire format: 1-byte version (0x01) + 12-byte random nonce + ciphertext||16-byte GCM tag
_VERSION_BYTE = b"\x01"
_NONCE_SIZE = 12

# Cookie constants
SESSION_COOKIE_NAME = "mailsquish_session"
OAUTH_STATE_COOKIE_NAME = "oauth_state"
SESSION_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # 7 days
OAUTH_STATE_MAX_AGE_SECONDS = 10 * 60  # 10 minutes


def encrypt_token(plaintext: str, key: bytes) -> bytes:
    """Encrypt an OAuth token string with AES-256-GCM into raw BYTEA bytes."""
    if len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    if not isinstance(plaintext, str) or not plaintext:
        raise ValueError("Token plaintext must be a non-empty string")
    nonce = os.urandom(_NONCE_SIZE)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), associated_data=None)
    return _VERSION_BYTE + nonce + ciphertext


def decrypt_token(blob: bytes, key: bytes) -> str:
    """Decrypt AES-256-GCM BYTEA bytes back into the original OAuth token string."""
    if len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    if not blob or len(blob) < 1 + _NONCE_SIZE + 16:
        raise ValueError("Encrypted token blob is truncated or empty")
    if blob[:1] != _VERSION_BYTE:
        raise ValueError(f"Unsupported token envelope version: {blob[:1]!r}")
    nonce = blob[1 : 1 + _NONCE_SIZE]
    ciphertext = blob[1 + _NONCE_SIZE :]
    aesgcm = AESGCM(key)
    try:
        plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, associated_data=None)
    except InvalidTag as exc:
        raise ValueError("Token decryption failed: invalid authentication tag") from exc
    return plaintext_bytes.decode("utf-8")


def encrypt_token_dict(tokens: Dict[str, Any], key: bytes) -> bytes:
    """Encrypt a JSON-serializable OAuth token bundle (access_token, refresh_token, etc.)."""
    return encrypt_token(json.dumps(tokens, separators=(",", ":")), key)


def decrypt_token_dict(blob: bytes, key: bytes) -> Dict[str, Any]:
    """Decrypt a JSON OAuth token bundle encrypted with encrypt_token_dict."""
    raw = decrypt_token(blob, key)
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Decrypted token payload is not a JSON object")
    return parsed


# =============================================================================
# Signed HttpOnly Session Cookies (HMAC-SHA256 JWT)
# =============================================================================

class SessionAuthError(Exception):
    """Raised when the signed session cookie is missing, invalid, or expired."""


def create_session_token(
    user_id: str,
    email: str,
    settings: Settings,
    max_age_seconds: int = SESSION_MAX_AGE_SECONDS,
) -> str:
    """Issue a signed HS256 JWT storing ``user_id`` and ``email`` for the session cookie."""
    now = int(time.time())
    payload = {
        "user_id": str(user_id),
        "email": email.lower(),
        "iat": now,
        "exp": now + max_age_seconds,
    }
    return jwt.encode(
        payload,
        settings.resolved_session_secret(),
        algorithm="HS256",
    )


def verify_session_token(token: Optional[str], settings: Settings) -> Dict[str, Any]:
    """Verify and decode a signed HS256 session cookie token."""
    if not token:
        raise SessionAuthError("Missing session cookie")
    try:
        claims = jwt.decode(
            token,
            settings.resolved_session_secret(),
            algorithms=["HS256"],
        )
    except jwt.PyJWTError as exc:
        raise SessionAuthError(f"Invalid or expired session: {exc}") from exc

    if not claims.get("user_id") or not claims.get("email"):
        raise SessionAuthError("Session token missing required claims")
    return claims


# =============================================================================
# Google Cloud Pub/Sub OIDC Push JWT Verification
# =============================================================================

class OIDCVerificationError(Exception):
    """Raised when a Google Pub/Sub push OIDC Bearer JWT fails verification."""


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


async def verify_pubsub_oidc(
    authorization_header: Optional[str],
    settings: Settings,
    http_client: Optional[httpx.AsyncClient] = None,
) -> Dict[str, Any]:
    """Verify Google Cloud Pub/Sub push OIDC Bearer JWT.

    Bypassed ONLY when ``settings.demo_mode`` is ``True``.
    In production, validates the token against Google's tokeninfo endpoint
    and enforces ``aud``, ``iss``, ``email``, and ``exp`` claims.
    """
    if settings.demo_mode:
        return {"demo_bypass": True, "email": "demo@mailsquish.local"}

    if not authorization_header or not authorization_header.startswith("Bearer "):
        raise OIDCVerificationError("Missing or malformed Bearer Authorization header")

    token = authorization_header.split(" ", 1)[1].strip()
    if not token or token.count(".") != 2:
        raise OIDCVerificationError("Invalid JWT structure")

    close_client = False
    client = http_client
    if client is None:
        client = httpx.AsyncClient(timeout=5.0)
        close_client = True

    try:
        resp = await client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": token},
        )
        if resp.status_code != 200:
            raise OIDCVerificationError(f"OIDC tokeninfo rejected token (HTTP {resp.status_code})")
        claims = resp.json()
    finally:
        if close_client:
            await client.aclose()

    issuer = claims.get("iss", "")
    if issuer not in ("https://accounts.google.com", "accounts.google.com"):
        raise OIDCVerificationError(f"Unexpected token issuer: {issuer}")

    exp = int(claims.get("exp", 0))
    if exp <= int(time.time()):
        raise OIDCVerificationError("OIDC token is expired")

    if settings.google_pubsub_audience:
        if claims.get("aud") != settings.google_pubsub_audience:
            raise OIDCVerificationError("OIDC token audience mismatch")

    if settings.google_pubsub_service_account:
        if claims.get("email") != settings.google_pubsub_service_account:
            raise OIDCVerificationError("OIDC service account email mismatch")
        if str(claims.get("email_verified", "false")).lower() != "true":
            raise OIDCVerificationError("OIDC service account email not verified")

    return claims
