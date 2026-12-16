"""Data access for coach accounts: login and the current-coach check."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.plan import AppUser


@dataclass(frozen=True)
class Coach:
    id: int
    display_name: str
    email: str = ""
    # tokens issued before this moment are rejected (a password change logs out other sessions)
    password_changed_at: datetime | None = None


@dataclass(frozen=True)
class LoginAccount:
    id: int
    password_hash: str


class AccountRepository(Protocol):
    async def get_active_coach(self, user_id: int) -> Coach | None: ...
    async def find_login(self, email: str) -> LoginAccount | None: ...
    async def record_login(self, user_id: int) -> None: ...
    async def commit(self) -> None: ...


def _is_active_coach():
    # has_role(): migration 0001
    return AppUser.is_active & func.kinetune.has_role(AppUser.id, "coach")


class SqlAlchemyAccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_coach(self, user_id: int) -> Coach | None:
        """The account if it is active and holds the coach role."""
        stmt = select(AppUser.id, AppUser.display_name, AppUser.email, AppUser.password_changed_at).where(
            AppUser.id == user_id, _is_active_coach()
        )
        row = (await self._session.execute(stmt)).first()
        if row is None:
            return None
        return Coach(
            id=row.id,
            display_name=row.display_name,
            email=row.email,
            password_changed_at=row.password_changed_at,
        )

    async def find_login(self, email: str) -> LoginAccount | None:
        """An active coach account with this e-mail (stored in lower case, ck_app_user_email_lower)."""
        stmt = select(AppUser.id, AppUser.password_hash).where(AppUser.email == email, _is_active_coach())
        row = (await self._session.execute(stmt)).first()
        return LoginAccount(id=row.id, password_hash=row.password_hash) if row else None

    async def record_login(self, user_id: int) -> None:
        await self._session.execute(
            update(AppUser).where(AppUser.id == user_id).values(last_login_at=func.now())
        )

    async def commit(self) -> None:
        await self._session.commit()
