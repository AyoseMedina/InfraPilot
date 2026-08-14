"""Password hashing, JWT and agent token primitives."""

from __future__ import annotations

from datetime import timedelta

import pytest

from api.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_agent_token,
    hash_agent_token,
    hash_password,
    verify_password,
)


def test_password_round_trip():
    hashed = hash_password("correct horse battery staple")
    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)


def test_password_hashes_are_salted():
    assert hash_password("same") != hash_password("same")


def test_password_longer_than_bcrypt_limit_is_supported():
    """bcrypt truncates at 72 bytes; the sha256 pre-hash must avoid that."""
    base = "a" * 100
    hashed = hash_password(base + "SUFFIX-ONE")
    assert verify_password(base + "SUFFIX-ONE", hashed)
    assert not verify_password(base + "SUFFIX-TWO", hashed)


def test_empty_password_is_rejected():
    with pytest.raises(ValueError):
        hash_password("")
    assert not verify_password("", "whatever")


def test_verify_password_with_garbage_hash():
    assert not verify_password("secret", "not-a-bcrypt-hash")


def test_access_token_round_trip():
    token = create_access_token("alice", "admin")
    claims = decode_token(token, expected_type="access")
    assert claims["sub"] == "alice"
    assert claims["role"] == "admin"


def test_refresh_token_type_is_enforced():
    refresh = create_refresh_token("alice")
    assert decode_token(refresh, expected_type="refresh")["sub"] == "alice"
    with pytest.raises(TokenError):
        decode_token(refresh, expected_type="access")


def test_expired_token_is_rejected():
    token = create_access_token("alice", "viewer", expires_delta=timedelta(seconds=-10))
    with pytest.raises(TokenError, match="expired"):
        decode_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token("alice", "viewer")
    with pytest.raises(TokenError):
        decode_token(token[:-3] + "abc")


def test_agent_tokens_are_unique_and_hashed():
    plaintext, prefix, digest = generate_agent_token()
    assert plaintext.startswith(prefix)
    assert digest == hash_agent_token(plaintext)
    assert len(digest) == 64
    assert generate_agent_token()[0] != plaintext
