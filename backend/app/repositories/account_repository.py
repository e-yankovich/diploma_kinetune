"""Data access for coach accounts: login, the current-coach check, Settings and the account script."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.plan import AppUser, Role, UserRole

COACH_ROLE = "coach"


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


@dataclass(frozen=True)
class AccountRow:
    """Any account, for the maintenance script (also inactive ones and other roles)."""

    id: int
    email: str
    display_name: str
    is_active: bool
    roles: tuple[str, ...]
    last_login_at: datetime | None = None


class AccountRepository(Protocol):
    async def get_active_coach(self, user_id: int) -> Coach | None: ...
    async def find_login(self, email: str) -> LoginAccount | None: ...
    async def record_login(self, user_id: int) -> None: ...
    async def get_password_hash(self, user_id: int) -> str | None: ...
    async def set_password_hash(self, user_id: int, password_hash: str) -> None: ...
    async def set_display_name(self, user_id: int, display_name: str) -> None: ...
    async def set_active(self, user_id: int, active: bool) -> None: ...
    async def find_account(self, email: str) -> AccountRow | None: ...
    async def list_accounts(self) -> list[AccountRow]: ...
    async def create_coach(self, email: str, display_name: str, password_hash: str) -> int: ...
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

    async def get_password_hash(self, user_id: int) -> str | None:
        return await self._session.scalar(select(AppUser.password_hash).where(AppUser.id == user_id))

    async def set_password_hash(self, user_id: int, password_hash: str) -> None:
        # the trigger trg_app_user_password_changed sets password_changed_at (migration 0006)
        await self._session.execute(
            update(AppUser).where(AppUser.id == user_id).values(password_hash=password_hash)
        )

    async def set_display_name(self, user_id: int, display_name: str) -> None:
        await self._session.execute(
            update(AppUser).where(AppUser.id == user_id).values(display_name=display_name)
        )

    async def set_active(self, user_id: int, active: bool) -> None:
        await self._session.execute(update(AppUser).where(AppUser.id == user_id).values(is_active=active))

    def _accounts_query(self):
        roles = (
            select(func.array_agg(Role.code).filter(Role.code.is_not(None)))
            .select_from(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == AppUser.id)
            .scalar_subquery()
        )
        return select(
            AppUser.id,
            AppUser.email,
            AppUser.display_name,
            AppUser.is_active,
            AppUser.last_login_at,
            roles.label("roles"),
        )

    @staticmethod
    def _account(row) -> AccountRow:
        return AccountRow(
            id=row.id,
            email=row.email,
            display_name=row.display_name,
            is_active=row.is_active,
            roles=tuple(sorted(row.roles or ())),
            last_login_at=row.last_login_at,
        )

    async def find_account(self, email: str) -> AccountRow | None:
        row = (await self._session.execute(self._accounts_query().where(AppUser.email == email))).first()
        return self._account(row) if row else None

    async def list_accounts(self) -> list[AccountRow]:
        rows = (await self._session.execute(self._accounts_query().order_by(AppUser.id))).all()
        return [self._account(row) for row in rows]

    async def create_coach(self, email: str, display_name: str, password_hash: str) -> int:
        user_id = await self._session.scalar(
            insert(AppUser)
            .values(email=email, display_name=display_name, password_hash=password_hash)
            .returning(AppUser.id)
        )
        role_id = select(Role.id).where(Role.code == COACH_ROLE).scalar_subquery()
        await self._session.execute(insert(UserRole).values(user_id=user_id, role_id=role_id))
        return user_id

    async def commit(self) -> None:
        await self._session.commit()
