"""Password hashing, JWT handling and agent token generation."""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import timedelta
from typing import Any, Literal

import bcrypt
import jwt

from api.config import get_settings
from api.utils import utcnow

TokenType = Literal["access", "refresh"]

AGENT_TOKEN_BYTES = 32
AGENT_TOKEN_PREFIX_LEN = 8


class TokenError(Exception):
    """Raised when a JWT cannot be decoded or is of the wrong type."""


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
def _prehash(password: str) -> bytes:
    """Reduce a password to a fixed 44-byte value.

    bcrypt silently truncates inputs beyond 72 bytes, so passwords are first
    hashed with SHA-256 and base64 encoded (the ``bcrypt_sha256`` scheme).
    """
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def hash_password(password: str) -> str:
    """Hash a plaintext password."""
    if not password:
        raise ValueError("password must not be empty")
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Check a plaintext password against a stored hash."""
    if not password or not hashed:
        return False
    try:
        return bcrypt.checkpw(_prehash(password), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# JSON Web Tokens
# ---------------------------------------------------------------------------
def _create_token(subject: str, token_type: TokenType, expires: timedelta, **claims: Any) -> str:
    settings = get_settings()
    issued_at = utcnow()
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": issued_at,
        "exp": issued_at + expires,
        "jti": secrets.token_hex(8),
        **claims,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(
    subject: str, role: str, expires_delta: timedelta | None = None
) -> str:
    settings = get_settings()
    expires = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    return _create_token(subject, "access", expires, role=role)


def create_refresh_token(subject: str, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    expires = expires_delta or timedelta(days=settings.refresh_token_expire_days)
    return _create_token(subject, "refresh", expires)


def decode_token(token: str, expected_type: TokenType | None = None) -> dict[str, Any]:
    """Decode and validate a JWT, raising :class:`TokenError` on failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("token has expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("invalid token") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise TokenError(f"expected a {expected_type} token")
    return payload


# ---------------------------------------------------------------------------
# Agent tokens
# ---------------------------------------------------------------------------
def generate_agent_token() -> tuple[str, str, str]:
    """Return ``(plaintext, prefix, sha256_hash)`` for a fresh agent token."""
    plaintext = secrets.token_urlsafe(AGENT_TOKEN_BYTES)
    return plaintext, plaintext[:AGENT_TOKEN_PREFIX_LEN], hash_agent_token(plaintext)


def hash_agent_token(token: str) -> str:
    """Hash an agent token for storage/lookup."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
