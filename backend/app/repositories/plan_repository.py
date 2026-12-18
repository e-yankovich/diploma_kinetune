"""Data access for training plans.

Every query is limited to the plans of one coach. The calculated values
(duration, lock, last use) are computed in one query when the plans are
read, not stored (decision "Plans list", 10 Dec 2026).

Writes never commit by themselves: the service calls commit() once at the
end of a business operation, so one request is one transaction; on any
error nothing is committed and the session rolls back when it closes.
The rules of the plan (status order, lock, symmetric side) are also
database triggers, which stay the final guarantee.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import ColumnElement, Select, and_, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.library import Exercise, ExerciseJoint, ExerciseMuscle, Rule
from app.models.plan import Plan, PlanItem, v_plan_item
from app.models.session import TrainingSession
from app.schemas.pagination import PageParams
from app.schemas.plan import PlanDisplayStatus, PlanSort, PlanStatus
from app.schemas.session import SessionStatus
from app.services.plan_check import RELAXATION_FAMILY, CheckExercise, CheckItem

PLAN_CHECK_RULES = range(1, 9)  # BR1–BR8


@dataclass(frozen=True)
class PlanFilter:
    q: str | None = None
    display_status: PlanDisplayStatus | None = None  # None = all plans
    schedulable: bool = False  # only plans a session can use: reviewed (ready or locked)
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


@dataclass(frozen=True)
class LockedPlan:
    """A plan row locked FOR UPDATE for the rest of the transaction."""

    id: int
    status: str
    updated_at: datetime
    is_locked: bool


@dataclass(frozen=True)
class ItemRef:
    """Where an item stands; the service works out new positions from these."""

    id: int
    exercise_id: int
    phase: str
    position: int
    side: str
    reps_count: int


@dataclass(frozen=True)
class ExerciseFlags:
    id: int
    is_active: bool
    is_symmetric: bool


class PlanRepository(Protocol):
    async def list_plans(
        self, coach_id: int, flt: PlanFilter, page: PageParams
    ) -> tuple[list[PlanRow], int]: ...
    async def get_plan(self, coach_id: int, plan_id: int) -> PlanRow | None: ...
    async def list_items(self, plan_id: int) -> list[PlanItemRow]: ...
    async def lock_plan(self, coach_id: int, plan_id: int) -> LockedPlan | None: ...
    async def create_plan(self, coach_id: int, values: dict) -> int: ...
    async def update_plan(self, plan_id: int, values: dict) -> None: ...
    async def list_item_refs(self, plan_id: int) -> list[ItemRef]: ...
    async def insert_item(
        self, plan_id: int, exercise_id: int, phase: str, position: int, side: str, reps_count: int
    ) -> int: ...
    async def update_item(self, item_id: int, values: dict) -> None: ...
    async def delete_item(self, item_id: int) -> None: ...
    async def get_exercise_flags(self, exercise_id: int) -> ExerciseFlags | None: ...
    async def duplicate_plan(self, plan_id: int, title: str | None) -> int: ...
    async def commit(self) -> None: ...
    async def list_check_items(self, plan_id: int) -> list[CheckItem]:
        """Items in class order with what the rules need: mode, difficulty, body areas, compensations.

        Fixed number of queries whatever the plan size (NFR2: ≤ 1 s for 20 exercises).
        """
        return await load_check_items(self._session, v_plan_item, v_plan_item.c.plan_id == plan_id)

    async def rule_templates(self) -> dict[int, str]: ...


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
            func.count().filter(TrainingSession.status != SessionStatus.OPEN).label("used_count"),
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
        if flt.schedulable:
            stmt = stmt.where(Plan.status == PlanStatus.REVIEWED.value)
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

    # ---- writes (one transaction per business operation; see the module docstring) ----

    async def lock_plan(self, coach_id: int, plan_id: int) -> LockedPlan | None:
        """Lock the plan row first (lock order session -> plan -> plan_item), then read the lock.

        Closing a check-in locks the plan row FOR SHARE, so after this the lock
        state cannot change until the transaction ends.
        """
        plan = await self._session.scalar(
            select(Plan).where(Plan.id == plan_id, Plan.coach_id == coach_id).with_for_update()
        )
        if plan is None:
            return None
        is_locked = await self._session.scalar(select(func.kinetune.plan_is_locked(plan_id)))
        return LockedPlan(id=plan.id, status=plan.status, updated_at=plan.updated_at, is_locked=is_locked)

    async def create_plan(self, coach_id: int, values: dict) -> int:
        return await self._session.scalar(insert(Plan).values(coach_id=coach_id, **values).returning(Plan.id))

    async def update_plan(self, plan_id: int, values: dict) -> None:
        # the trigger moves a changed plan back to draft and sets updated_at
        await self._session.execute(update(Plan).where(Plan.id == plan_id).values(**values))

    async def list_item_refs(self, plan_id: int) -> list[ItemRef]:
        result = await self._session.execute(
            select(
                PlanItem.id,
                PlanItem.exercise_id,
                PlanItem.phase,
                PlanItem.position,
                PlanItem.side,
                PlanItem.reps_count,
            )
            .where(PlanItem.plan_id == plan_id)
            .order_by(PlanItem.phase, PlanItem.position)
        )
        return [ItemRef(*row) for row in result]

    async def insert_item(
        self, plan_id: int, exercise_id: int, phase: str, position: int, side: str, reps_count: int
    ) -> int:
        # UNIQUE (plan_id, phase, position) is deferred to COMMIT, so the other
        # items may still hold this position until the service moves them
        return await self._session.scalar(
            insert(PlanItem)
            .values(
                plan_id=plan_id,
                exercise_id=exercise_id,
                phase=phase,
                position=position,
                side=side,
                reps_count=reps_count,
            )
            .returning(PlanItem.id)
        )

    async def update_item(self, item_id: int, values: dict) -> None:
        await self._session.execute(update(PlanItem).where(PlanItem.id == item_id).values(**values))

    async def delete_item(self, item_id: int) -> None:
        await self._session.execute(delete(PlanItem).where(PlanItem.id == item_id))

    async def get_exercise_flags(self, exercise_id: int) -> ExerciseFlags | None:
        row = (
            await self._session.execute(
                select(Exercise.id, Exercise.is_active, Exercise.is_symmetric).where(
                    Exercise.id == exercise_id
                )
            )
        ).first()
        return ExerciseFlags(*row) if row else None

    async def duplicate_plan(self, plan_id: int, title: str | None) -> int:
        """The copy with all items in one statement (duplicate_plan(), T9); a new draft."""
        return await self._session.scalar(select(func.kinetune.duplicate_plan(plan_id, title)))

    async def commit(self) -> None:
        await self._session.commit()

    # ---- plan check (BR1–BR8) ----

    async def list_check_items(self, plan_id: int) -> list[CheckItem]:
        """Items in class order with what the rules need: mode, difficulty, body areas, compensations.

        Fixed number of queries whatever the plan size (NFR2: ≤ 1 s for 20 exercises).
        """
        stmt = (
            select(v_plan_item, Exercise)
            .join(Exercise, Exercise.id == v_plan_item.c.exercise_id)
            .where(v_plan_item.c.plan_id == plan_id)
            .order_by(v_plan_item.c.seq)
            .options(
                selectinload(Exercise.joints).joinedload(ExerciseJoint.joint),
                selectinload(Exercise.muscles).joinedload(ExerciseMuscle.muscle),
                selectinload(Exercise.compensations),
                selectinload(Exercise.families),
            )
        )
        result = await self._session.execute(stmt)
        exercises: dict[int, CheckExercise] = {}
        items = []
        for row in result:
            ex = row.Exercise
            if ex.id not in exercises:
                exercises[ex.id] = _check_exercise(ex)
            items.append(
                CheckItem(
                    id=row.plan_item_id,
                    seq=row.seq,
                    phase=row.phase,
                    side=row.side,
                    duration_sec=row.duration_sec,
                    exercise=exercises[ex.id],
                )
            )
        return items

    async def rule_templates(self) -> dict[int, str]:
        result = await self._session.execute(
            select(Rule.id, Rule.explanation).where(Rule.id.in_(PLAN_CHECK_RULES))
        )
        return {rule_id: text for rule_id, text in result}


async def load_check_items(session: AsyncSession, source, condition) -> list[CheckItem]:
    """The check items of a plan view in class order: v_plan_item (the plan) or v_session_plan
    (the concrete plan of a session: the exercise after accepted replacements). Both views
    have plan_item_id, seq, phase, side, exercise_id and duration_sec."""
    stmt = (
        select(source, Exercise)
        .join(Exercise, Exercise.id == source.c.exercise_id)
        .where(condition)
        .order_by(source.c.seq)
        .options(
            selectinload(Exercise.joints).joinedload(ExerciseJoint.joint),
            selectinload(Exercise.muscles).joinedload(ExerciseMuscle.muscle),
            selectinload(Exercise.compensations),
            selectinload(Exercise.families),
        )
    )
    result = await session.execute(stmt)
    exercises: dict[int, CheckExercise] = {}
    items = []
    for row in result:
        ex = row.Exercise
        if ex.id not in exercises:
            exercises[ex.id] = _check_exercise(ex)
        items.append(
            CheckItem(
                id=row.plan_item_id,
                seq=row.seq,
                phase=row.phase,
                side=row.side,
                duration_sec=row.duration_sec,
                exercise=exercises[ex.id],
            )
        )
    return items


def _check_exercise(ex: Exercise) -> CheckExercise:
    main_areas = {j.joint.body_area_id for j in ex.joints if j.is_primary} | {
        m.muscle.body_area_id for m in ex.muscles if m.is_primary
    }
    all_areas = {j.joint.body_area_id for j in ex.joints} | {m.muscle.body_area_id for m in ex.muscles}
    return CheckExercise(
        id=ex.id,
        name=ex.name,
        mode=ex.mode,
        difficulty=ex.difficulty,
        is_symmetric=ex.is_symmetric,
        main_areas=frozenset(main_areas),
        all_areas=frozenset(all_areas),
        compensations=tuple((c.id, c.name) for c in ex.compensations),
        is_relaxation=any(f.name.lower() == RELAXATION_FAMILY for f in ex.families),
    )
