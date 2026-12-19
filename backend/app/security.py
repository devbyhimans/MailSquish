"""Security primitives: AES-256-GCM token encryption and Pub/Sub OIDC JWT verification."""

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
from jwt import PyJWKClient

from app.config import Settings

# Wire format: 1-byte version (0x01) + 12-byte random nonce + ciphertext||16-byte GCM tag
_VERSION_BYTE = b"\x01"
_NONCE_SIZE = 12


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


# =============================================================================
# Neon Managed Better Auth JWT Verification (JWKS)
# =============================================================================

class NeonAuthError(Exception):
    """Raised when a Neon Auth Bearer JWT is missing, invalid, or expired."""


_jwks_clients: Dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    client = _jwks_clients.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300)
        _jwks_clients[jwks_url] = client
    return client


def verify_neon_auth_jwt(
    authorization_header: Optional[str],
    settings: Settings,
) -> Dict[str, Any]:
    """Verify a Neon Auth Bearer JWT against ``NEON_AUTH_JWKS_URL``.

    Validates signature via JWKS (EdDSA / RS256 / ES256), expiration, and issuer
    (when ``NEON_AUTH_BASE_URL`` is configured). Returns decoded JWT claims
    containing ``sub`` (Neon Auth user ID) and optionally ``email`` / ``name``.
    """
    if not authorization_header or not authorization_header.startswith("Bearer "):
        raise NeonAuthError("Missing or malformed Bearer Authorization header")

    token = authorization_header.split(" ", 1)[1].strip()
    if not token or token.count(".") != 2:
        raise NeonAuthError("Invalid JWT structure")

    jwks_url = settings.neon_auth_jwks_url.strip()
    if not jwks_url:
        raise NeonAuthError("NEON_AUTH_JWKS_URL is not configured")

    try:
        jwk_client = _get_jwks_client(jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        decode_kwargs: Dict[str, Any] = {
            "algorithms": ["EdDSA", "RS256", "ES256"],
            "options": {"verify_aud": False},
        }
        claims = jwt.decode(token, signing_key.key, **decode_kwargs)
    except jwt.PyJWTError as exc:
        raise NeonAuthError(f"Invalid Neon Auth JWT: {exc}") from exc

    if not claims.get("sub"):
        raise NeonAuthError("JWT missing required 'sub' claim")

    # Validate issuer origin matches NEON_AUTH_BASE_URL when configured
    base_url = settings.neon_auth_base_url.strip().rstrip("/")
    iss = str(claims.get("iss", "")).rstrip("/")
    if base_url and iss:
        # Neon Auth issuer may be either the origin or full base URL
        base_origin = base_url.split("/", 3)[:3]
        base_origin_str = "/".join(base_origin)
        if iss not in (base_url, base_origin_str):
            raise NeonAuthError(f"Unexpected JWT issuer: {iss}")

    return claims
