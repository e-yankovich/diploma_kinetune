"""Data access of the public check-in form: a session by its token, the form's body areas,
and writing one anonymous answer. Nothing here reads or stores who answered."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import BodyArea
from app.models.plan import AppUser
from app.models.session import Checkin, CheckinDiscomfort, TrainingSession


@dataclass(frozen=True)
class TokenSession:
    id: int
    status: str
    coach_name: str
    starts_at: datetime
    checkin_count: int


@dataclass(frozen=True)
class FormBodyArea:
    id: int
    code: str
    name_en: str
    name_ru: str


class CheckinRepository(Protocol):
    async def find_session(self, token: str, *, lock: bool = False) -> TokenSession | None: ...
    async def form_body_areas(self) -> list[FormBodyArea]: ...
    async def add_checkin(self, session_id: int, values: dict, body_area_ids: list[int]) -> None: ...
    async def commit(self) -> None: ...


class SqlAlchemyCheckinRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_session(self, token: str, *, lock: bool = False) -> TokenSession | None:
        """The session of a check-in token. With lock=True the row is locked FOR UPDATE first, so
        answers to one session are written one after another and the limit cannot be passed."""
        query = (
            select(TrainingSession, AppUser.display_name)
            .join(AppUser, AppUser.id == TrainingSession.coach_id)
            .where(TrainingSession.checkin_token == token)
        )
        if lock:
            query = query.with_for_update(of=TrainingSession)
        found = (await self._session.execute(query)).first()
        if found is None:
            return None
        row, coach_name = found
        count = await self._session.scalar(
            select(func.count()).select_from(Checkin).where(Checkin.session_id == row.id)
        )
        return TokenSession(row.id, row.status, coach_name, row.starts_at, count or 0)

    async def form_body_areas(self) -> list[FormBodyArea]:
        rows = await self._session.scalars(
            select(BodyArea).where(BodyArea.is_in_checkin).order_by(BodyArea.id)
        )
        return [FormBodyArea(b.id, b.code, b.name_en, b.name_ru) for b in rows]

    async def add_checkin(self, session_id: int, values: dict, body_area_ids: list[int]) -> None:
        checkin_id = await self._session.scalar(
            insert(Checkin).values(session_id=session_id, **values).returning(Checkin.id)
        )
        if body_area_ids:
            await self._session.execute(
                insert(CheckinDiscomfort),
                [{"checkin_id": checkin_id, "body_area_id": area} for area in body_area_ids],
            )

    async def commit(self) -> None:
        await self._session.commit()
