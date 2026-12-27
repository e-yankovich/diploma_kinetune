"""Passwords, access tokens and the login service (no database)."""

import asyncio
import warnings
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from jwt.warnings import InsecureKeyLengthWarning

from app.core.errors import InvalidCredentialsError, UnauthorizedError
from app.core.security import (
    TOKEN_LIFETIME,
    hash_password,
    issue_token,
    read_token,
    verify_password,
)
from app.services.auth_service import AuthService
from tests.fakes import COACH, FakeAccountRepository

SECRET = "s" * 40


def _hs512_token() -> str:
    """A token signed with the right key but HS512, which read_token must refuse.

    PyJWT warns that a 40-byte key is short for HS512; the key must stay the
    same to show that only the algorithm makes the difference.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", InsecureKeyLengthWarning)
        return jwt.encode({"sub": "2", "iat": 1, "exp": 4_000_000_000}, SECRET, algorithm="HS512")


PASSWORD = "Test-Only-2026!"
PASSWORD_HASH = hash_password(PASSWORD)
# relative to the real clock: read_token checks "exp" against it, so a fixed
# date made the round trip fail seven days later (27 Dec 2026)
NOW = datetime.now(UTC).replace(microsecond=0)


class TestPasswords:
    def test_argon2id_hash_matches_the_database_check(self):
        assert PASSWORD_HASH.startswith("$argon2id$v=19$m=")
        assert verify_password(PASSWORD_HASH, PASSWORD)
        assert not verify_password(PASSWORD_HASH, "wrong password")

    def test_a_broken_hash_is_a_failed_check_not_an_error(self):
        assert not verify_password("not a hash", PASSWORD)


class TestTokens:
    def test_round_trip(self):
        claims = read_token(issue_token(2, SECRET, NOW), SECRET)
        assert claims is not None
        assert (claims.coach_id, claims.issued_at) == (2, NOW)

    def test_lives_seven_days(self):
        payload = jwt.decode(issue_token(2, SECRET, NOW), SECRET, algorithms=["HS256"])
        assert payload["exp"] - payload["iat"] == TOKEN_LIFETIME.total_seconds() == 7 * 24 * 3600

    @pytest.mark.parametrize(
        "token",
        [
            "",
            "not.a.token",
            issue_token(2, "another key of forty characters ........", NOW),  # other signature
            issue_token(2, SECRET, datetime.now(UTC) - TOKEN_LIFETIME - timedelta(seconds=1)),  # expired
            jwt.encode({"sub": "2", "iat": 1, "exp": 4_000_000_000}, None, algorithm="none"),  # unsigned
            jwt.encode({"sub": "2", "iat": 1}, SECRET, algorithm="HS256"),  # no expiry
            jwt.encode({"sub": "abc", "iat": 1, "exp": 4_000_000_000}, SECRET, algorithm="HS256"),
            _hs512_token(),  # right key, another algorithm
        ],
    )
    def test_invalid_tokens_are_rejected(self, token):
        assert read_token(token, SECRET) is None


def run(coro):
    return asyncio.run(coro)


def service(accounts: FakeAccountRepository, now: datetime = NOW) -> AuthService:
    return AuthService(accounts, SECRET, clock=lambda: now)


def accounts_with_password() -> FakeAccountRepository:
    return FakeAccountRepository(password_hashes={COACH.id: PASSWORD_HASH})


class TestLogin:
    def test_right_password_gives_the_coach_and_a_token(self):
        accounts = accounts_with_password()
        coach, token = run(service(accounts).login(" Laura@Kinetune.TEST ", PASSWORD))
        assert coach == COACH
        assert read_token(token, SECRET).coach_id == COACH.id
        assert accounts.logins == [COACH.id] and accounts.commits == 1

    @pytest.mark.parametrize(
        "email, password",
        [("laura@kinetune.test", "wrong password"), ("nobody@kinetune.test", PASSWORD)],
    )
    def test_wrong_email_or_password_is_one_error(self, email, password):
        accounts = accounts_with_password()
        with pytest.raises(InvalidCredentialsError, match="Wrong email or password"):
            run(service(accounts).login(email, password))
        assert accounts.logins == [] and accounts.commits == 0


class TestAuthenticate:
    def test_a_valid_token_gives_the_coach(self):
        token = issue_token(COACH.id, SECRET, datetime.now(UTC))
        assert run(service(FakeAccountRepository()).authenticate(token)) == COACH

    def test_an_inactive_account_is_rejected(self):
        token = issue_token(COACH.id, SECRET, datetime.now(UTC))
        with pytest.raises(UnauthorizedError):
            run(service(FakeAccountRepository(coaches={})).authenticate(token))

    def test_a_token_issued_before_the_password_change_is_rejected(self):
        now = datetime.now(UTC)
        changed = replace(COACH, password_changed_at=now)
        accounts = FakeAccountRepository(coaches={COACH.id: changed})
        just_before = issue_token(COACH.id, SECRET, now - timedelta(milliseconds=1))
        with pytest.raises(UnauthorizedError, match="password was changed"):
            run(service(accounts).authenticate(just_before))
        assert run(service(accounts).authenticate(issue_token(COACH.id, SECRET, now))) == changed
