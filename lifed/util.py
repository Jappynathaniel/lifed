"""Small helpers shared across Lifed."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timezone

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_id() -> str:
    """128 bits of randomness: not guessable, not sequential."""
    return secrets.token_urlsafe(16)


def sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def norm_email(raw: str) -> str:
    return raw.strip().lower()

