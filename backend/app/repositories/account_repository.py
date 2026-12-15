"""Data access for coach accounts (only what the current-coach check needs)."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.plan import AppUser


@dataclass(frozen=True)
class Coach:
    id: int
    display_name: str


class AccountRepository(Protocol):
    async def get_active_coach(self, user_id: int) -> Coach | None: ...


class SqlAlchemyAccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_coach(self, user_id: int) -> Coach | None:
        """The account if it is active and holds the coach role (has_role(), migration 0001)."""
        stmt = select(AppUser.id, AppUser.display_name).where(
            AppUser.id == user_id, AppUser.is_active, func.kinetune.has_role(AppUser.id, "coach")
        )
        row = (await self._session.execute(stmt)).first()
        return Coach(id=row.id, display_name=row.display_name) if row else None
