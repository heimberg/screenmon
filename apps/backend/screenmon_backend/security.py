"""Security utilities for token and signature handling."""

from __future__ import annotations

import hmac
import secrets
import string
from dataclasses import dataclass
from hashlib import sha256
from typing import Final


SESSION_CODE_ALPHABET: Final[str] = string.ascii_uppercase + string.digits


@dataclass(slots=True)
class TeacherPrincipal:
    teacher_id: str


def generate_session_code() -> str:
    """Return a random 5-character session code."""

    return "".join(secrets.choice(SESSION_CODE_ALPHABET) for _ in range(5))


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def generate_hmac_secret() -> str:
    return secrets.token_hex(16)


def compute_signature(secret: str, payload: bytes) -> str:
    return hmac.new(bytes.fromhex(secret), payload, sha256).hexdigest()
