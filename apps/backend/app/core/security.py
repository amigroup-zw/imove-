"""Security primitives: password hashing and opaque session tokens.

Sessions use opaque 256-bit tokens stored as a SHA-256 hash server-side
(document 09 §3). No JWTs for sessions (revocability matters more than
statelessness here).
"""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def generate_token() -> str:
    """Opaque session token (the client holds the raw value)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Hash stored in the sessions table."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
