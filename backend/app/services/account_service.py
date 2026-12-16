"""Coach accounts: the coach's own Settings (name, password) and the maintenance
operations of the account script (create, reset password, deactivate, list).

There is no sign-up and no "forgot password" (decided 10 Dec 2026): accounts
are created and passwords reset only by the script, with the same password
rules as Settings (app.core.security.password_problem).
"""

import re

from app.core.errors import ConflictError, InvalidValueError, NotFoundError
from app.core.security import hash_password, normalize_email, password_problem, verify_password
from app.repositories.account_repository import AccountRepository, AccountRow, Coach

# a plain shape check; the address is never used to send mail in the MVP
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_MAX_LENGTH = 254
NAME_MAX_LENGTH = 80


def clean_display_name(display_name: str, location: str = "body.display_name") -> str:
    name = " ".join(display_name.split())
    if not name:
        raise InvalidValueError(location, "The name must not be empty")
    if len(name) > NAME_MAX_LENGTH:
        raise InvalidValueError(location, f"The name must have at most {NAME_MAX_LENGTH} characters")
    return name


def check_new_password(password: str, location: str = "body.new_password") -> None:
    problem = password_problem(password)
    if problem:
        raise InvalidValueError(location, problem)


class AccountService:
    def __init__(self, accounts: AccountRepository) -> None:
        self._accounts = accounts

    # ------------------------------------------------------------- Settings

    async def change_display_name(self, coach: Coach, display_name: str) -> Coach:
        name = clean_display_name(display_name)
        if name != coach.display_name:
            await self._accounts.set_display_name(coach.id, name)
            await self._accounts.commit()
        return await self._reload(coach.id)

    async def change_password(self, coach: Coach, current_password: str, new_password: str) -> Coach:
        """Checks the current password, stores the new hash. The database moves
        password_changed_at, so every token issued before now is refused."""
        stored = await self._accounts.get_password_hash(coach.id)
        if stored is None or not verify_password(stored, current_password):
            raise InvalidValueError("body.current_password", "The current password is wrong")
        check_new_password(new_password)
        if new_password == current_password:
            raise InvalidValueError("body.new_password", "The new password must differ from the current one")
        await self._accounts.set_password_hash(coach.id, hash_password(new_password))
        await self._accounts.commit()
        return await self._reload(coach.id)

    async def _reload(self, coach_id: int) -> Coach:
        coach = await self._accounts.get_active_coach(coach_id)
        if coach is None:  # deactivated meanwhile
            raise NotFoundError("The account is not active")
        return coach

    # ---------------------------------------------------- account script

    async def create_coach(self, email: str, display_name: str, password: str) -> AccountRow:
        address = normalize_email(email)
        if len(address) > EMAIL_MAX_LENGTH or not EMAIL_PATTERN.match(address):
            raise InvalidValueError("email", "Not a valid e-mail address")
        name = clean_display_name(display_name, "name")
        check_new_password(password, "password")
        if await self._accounts.find_account(address) is not None:
            raise ConflictError(f"An account with the e-mail {address} already exists")
        await self._accounts.create_coach(address, name, hash_password(password))
        await self._accounts.commit()
        return await self._existing(address)

    async def reset_password(self, email: str, password: str) -> AccountRow:
        """Also logs out every session of the account (password_changed_at moves)."""
        account = await self._existing(normalize_email(email))
        check_new_password(password, "password")
        await self._accounts.set_password_hash(account.id, hash_password(password))
        await self._accounts.commit()
        return account

    async def set_active(self, email: str, active: bool) -> AccountRow:
        """A deactivated coach is refused at the next request (the token check reads is_active)."""
        account = await self._existing(normalize_email(email))
        if account.is_active != active:
            await self._accounts.set_active(account.id, active)
            await self._accounts.commit()
        return await self._existing(account.email)

    async def list_accounts(self) -> list[AccountRow]:
        return await self._accounts.list_accounts()

    async def _existing(self, email: str) -> AccountRow:
        account = await self._accounts.find_account(email)
        if account is None:
            raise NotFoundError(f"No account with the e-mail {email}")
        return account
