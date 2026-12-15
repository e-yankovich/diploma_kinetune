"""Data access for training plans.

Every query is limited to the plans of one coach. The calculated values
(duration, lock, last use) are computed in one query when the plans are
read, not stored (decision "Plans list", 10 Dec 2026).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import ColumnElement, Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import Exercise
from app.models.plan import Plan, TrainingSession, v_plan_item
from app.schemas.pagination import PageParams
from app.schemas.plan import PlanDisplayStatus, PlanSort, PlanStatus


@dataclass(frozen=True)
class PlanFilter:
    q: str | None = None
    display_status: PlanDisplayStatus | None = None  # None = all plans
    sort: PlanSort = PlanSort.RECENTLY_USED


@dataclass(frozen=True)
class PlanRow:
    id: int
    title: str
    notes: str | None
    status: str
    target_duration_min: int | None
    created_at: datetime
    updated_at: datetime
    is_locked: bool
    duration_sec: int
    item_count: int
    used_count: int
    last_used_at: datetime | None


@dataclass(frozen=True)
class PlanItemRow:
    id: int
    phase: str
    position: int
    side: str
    reps_count: int
    duration_sec: int
    exercise: Exercise


class PlanRepository(Protocol):
    async def list_plans(
        self, coach_id: int, flt: PlanFilter, page: PageParams
    ) -> tuple[list[PlanRow], int]: ...
    async def get_plan(self, coach_id: int, plan_id: int) -> PlanRow | None: ...
    async def list_items(self, plan_id: int) -> list[PlanItemRow]: ...


def _plans_query(coach_id: int) -> tuple[Select, dict[str, ColumnElement]]:
    """The plans of one coach with the calculated columns, and those columns by name."""
    durations = (
        select(
            v_plan_item.c.plan_id,
            func.sum(v_plan_item.c.duration_sec).label("duration_sec"),
            func.count().label("item_count"),
        )
        .group_by(v_plan_item.c.plan_id)
        .subquery()
    )
    sessions = (
        select(
            TrainingSession.plan_id,
            # used = the check-in is closed (the same sessions that lock the plan)
            func.count().filter(TrainingSession.status != "open").label("used_count"),
            func.max(TrainingSession.starts_at)
            .filter(TrainingSession.starts_at < func.now())
            .label("last_used_at"),
        )
        .group_by(TrainingSession.plan_id)
        .subquery()
    )
    calculated = {
        # the lock rule lives in the database (plan_is_locked(), migration 0006)
        "is_locked": func.kinetune.plan_is_locked(Plan.id),
        "duration_sec": func.coalesce(durations.c.duration_sec, 0),
        "item_count": func.coalesce(durations.c.item_count, 0),
        "used_count": func.coalesce(sessions.c.used_count, 0),
        "last_used_at": sessions.c.last_used_at,
    }
    stmt = (
        select(Plan, *(column.label(name) for name, column in calculated.items()))
        .outerjoin(durations, durations.c.plan_id == Plan.id)
        .outerjoin(sessions, sessions.c.plan_id == Plan.id)
        .where(Plan.coach_id == coach_id)
    )
    return stmt, calculated


def _status_condition(display_status: PlanDisplayStatus, is_locked: ColumnElement) -> ColumnElement:
    if display_status == PlanDisplayStatus.LOCKED:
        return is_locked
    if display_status == PlanDisplayStatus.READY:
        return and_(Plan.status == PlanStatus.REVIEWED.value, ~is_locked)
    return and_(Plan.status != PlanStatus.REVIEWED.value, ~is_locked)  # draft or completed


def _order(sort: PlanSort, calculated: dict[str, ColumnElement]) -> tuple:
    # id last everywhere: a stable order, so pages never overlap
    if sort == PlanSort.LAST_EDITED:
        return (Plan.updated_at.desc(), Plan.id.desc())
    if sort == PlanSort.TITLE:
        return (func.lower(Plan.title), Plan.id)
    if sort == PlanSort.DURATION:
        return (calculated["duration_sec"], Plan.id)
    # recently used: last used first; never-used plans after them, last edited first
    return (calculated["last_used_at"].desc().nulls_last(), Plan.updated_at.desc(), Plan.id.desc())


def _row(result_row) -> PlanRow:
    plan: Plan = result_row[0]
    return PlanRow(
        id=plan.id,
        title=plan.title,
        notes=plan.notes,
        status=plan.status,
        target_duration_min=plan.target_duration_min,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        is_locked=result_row.is_locked,
        duration_sec=result_row.duration_sec,
        item_count=result_row.item_count,
        used_count=result_row.used_count,
        last_used_at=result_row.last_used_at,
    )


class SqlAlchemyPlanRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_plans(self, coach_id: int, flt: PlanFilter, page: PageParams) -> tuple[list[PlanRow], int]:
        """One page of the coach's plans and the number of all plans that match the filter."""
        stmt, calculated = _plans_query(coach_id)
        if flt.q:
            stmt = stmt.where(Plan.title.ilike(f"%{flt.q}%"))  # bound parameter: no SQL injection
        if flt.display_status:
            stmt = stmt.where(_status_condition(flt.display_status, calculated["is_locked"]))
        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        result = await self._session.execute(
            stmt.order_by(*_order(flt.sort, calculated)).limit(page.limit).offset(page.offset)
        )
        return [_row(r) for r in result], total or 0

    async def get_plan(self, coach_id: int, plan_id: int) -> PlanRow | None:
        """None also for a plan of another coach: its existence is not revealed."""
        stmt, _ = _plans_query(coach_id)
        row = (await self._session.execute(stmt.where(Plan.id == plan_id))).first()
        return _row(row) if row else None

    async def list_items(self, plan_id: int) -> list[PlanItemRow]:
        stmt = (
            select(v_plan_item, Exercise)
            .join(Exercise, Exercise.id == v_plan_item.c.exercise_id)
            .where(v_plan_item.c.plan_id == plan_id)
            .order_by(v_plan_item.c.seq)
        )
        result = await self._session.execute(stmt)
        return [
            PlanItemRow(
                id=r.plan_item_id,
                phase=r.phase,
                position=r.position,
                side=r.side,
                reps_count=r.reps_count,
                duration_sec=r.duration_sec,
                exercise=r.Exercise,
            )
            for r in result
        ]
