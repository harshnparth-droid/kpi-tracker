from __future__ import annotations

import os
import re
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.db import Session
from app.models import LoginAttempt
from app.timeutil import now, to_naive_utc

LOCKOUT_LIMIT = 5
LOCKOUT_WINDOW = timedelta(minutes=15)
_DUMMY: str | None = None


def hasher() -> PasswordHasher:
    return PasswordHasher(
        time_cost=int(os.environ.get("HASH_TIME_COST", "2")),
        memory_cost=int(os.environ.get("HASH_MEMORY_COST", "19456")),
        parallelism=1,
    )


def hash_password(password: str) -> str:
    return hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return hasher().verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def dummy_hash() -> str:
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password("not-a-real-password")
    return _DUMMY


def recent_failures(bucket: str) -> int:
    start = to_naive_utc(now() - LOCKOUT_WINDOW)
    return (
        Session.query(LoginAttempt)
        .filter(
            LoginAttempt.bucket == bucket,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= start,
        )
        .count()
    )


def is_locked(bucket: str) -> bool:
    return recent_failures(bucket) >= LOCKOUT_LIMIT


def record_failure(bucket: str) -> None:
    Session.add(LoginAttempt(bucket=bucket, success=False, created_at=to_naive_utc(now())))
    Session.commit()


def clear_failures(bucket: str) -> None:
    Session.query(LoginAttempt).filter(LoginAttempt.bucket == bucket).delete()
    Session.commit()


def scrub(text: str) -> str:
    return re.sub(
        r"(?i)(password|secret|token)(\s*[:=]\s*)(\S+)",
        r"\1\2[redacted]",
        text or "",
    )
