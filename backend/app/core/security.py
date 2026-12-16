"""Passwords and coach access tokens, with proven libraries only (no own crypto).

Passwords: argon2id (argon2-cffi, RFC 9106 parameters of the library); the
database accepts no other hash (ck_app_user_password_argon2id).

Access tokens: JWT signed with HS256 (PyJWT). Claims: sub (coach id), iat and
exp (issued + TOKEN_LIFETIME). The token says only who the coach is; whether
the account is still active, still a coach and the token newer than the last
password change is checked in the database on every request (AuthService).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

TOKEN_LIFETIME = timedelta(days=7)
TOKEN_ALGORITHM = "HS256"

_hasher = PasswordHasher()  # argon2id with the library's default cost


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@cache
def _dummy_hash() -> str:
    return hash_password("no account has this password")


def spend_password_check_time(password: str) -> None:
    """Hash work for an unknown e-mail, so the answer time does not tell which e-mails exist."""
    verify_password(_dummy_hash(), password)


@dataclass(frozen=True)
class TokenClaims:
    coach_id: int
    issued_at: datetime


def issue_token(coach_id: int, secret: str, now: datetime) -> str:
    payload = {
        "sub": str(coach_id),
        "iat": int(now.timestamp()),
        "exp": int((now + TOKEN_LIFETIME).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=TOKEN_ALGORITHM)


def read_token(token: str, secret: str) -> TokenClaims | None:
    """The claims of a valid token; None if it is malformed, wrongly signed or expired."""
    try:
        payload = jwt.decode(
            token, secret, algorithms=[TOKEN_ALGORITHM], options={"require": ["sub", "iat", "exp"]}
        )
    except jwt.PyJWTError:
        return None
    subject = payload["sub"]
    if not (isinstance(subject, str) and subject.isdigit()):
        return None
    return TokenClaims(coach_id=int(subject), issued_at=datetime.fromtimestamp(payload["iat"], UTC))
