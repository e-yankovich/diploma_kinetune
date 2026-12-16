"""Coach login and the check of an access token (NFR5)."""

from collections.abc import Callable
from datetime import UTC, datetime

from app.core.errors import InvalidCredentialsError, UnauthorizedError
from app.core.security import (
    issue_token,
    read_token,
    spend_password_check_time,
    verify_password,
)
from app.repositories.account_repository import AccountRepository, Coach


def _now() -> datetime:
    return datetime.now(UTC)


class AuthService:
    def __init__(
        self, accounts: AccountRepository, secret: str, clock: Callable[[], datetime] = _now
    ) -> None:
        self._accounts = accounts
        self._secret = secret
        self._clock = clock

    async def login(self, email: str, password: str) -> tuple[Coach, str]:
        """The coach and a new access token. Any failure is the same InvalidCredentialsError."""
        account = await self._accounts.find_login(email.strip().lower())
        if account is None:
            spend_password_check_time(password)
            raise InvalidCredentialsError()
        if not verify_password(account.password_hash, password):
            raise InvalidCredentialsError()
        coach = await self._accounts.get_active_coach(account.id)
        if coach is None:  # deactivated between the two reads
            raise InvalidCredentialsError()
        await self._accounts.record_login(coach.id)
        await self._accounts.commit()
        return coach, issue_token(coach.id, self._secret, self._clock())

    async def authenticate(self, token: str) -> Coach:
        """The coach of a valid token: signed by us, not expired, account active with the
        coach role, and issued after the last password change."""
        claims = read_token(token, self._secret)
        if claims is None:
            raise UnauthorizedError("The session is invalid or has expired; log in again")
        coach = await self._accounts.get_active_coach(claims.coach_id)
        if coach is None:
            raise UnauthorizedError("The session is invalid or has expired; log in again")
        # iat has whole seconds, so the change is compared to the second as well
        changed = coach.password_changed_at
        if changed is not None and claims.issued_at < changed.replace(microsecond=0):
            raise UnauthorizedError("The password was changed; log in again")
        return coach
