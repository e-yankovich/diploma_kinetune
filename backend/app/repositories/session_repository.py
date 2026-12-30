"""Data access for sessions (classes) and the check-in counts.

Every query is limited to the sessions of one coach. The planned end,
the number of check-ins and the plan facts are computed when the sessions
are read, not stored. Writes never commit by themselves: the service calls
commit() once per business operation. The life cycle rules are database
triggers as well (migrations 0001, 0006), which stay the final guarantee.
Check-ins are only counted here, never listed one by one (US3.4).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import (
    ColumnElement,
    Select,
    delete,
    func,
    insert,
    literal_column,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import Exercise
from app.models.plan import Plan, v_plan_item
from app.models.recommendation import (
    Recommendation,
    RecommendationDecision,
    v_session_plan,
    v_used_recommendation,
)
from app.models.session import (
    Checkin,
    TrainingSession,
    v_checkin_discomfort,
    v_checkin_summary,
)
from app.repositories.group_repository import group_key, latest_group_name
from app.schemas.pagination import PageParams
from app.schemas.recommendation import Decision
from app.schemas.session import SessionScope, SessionStatus

GROUP_SUGGESTIONS = 10


@dataclass(frozen=True)
class SessionRow:
    id: int
    group_name: str
    starts_at: datetime
    ends_at: datetime
    status: str
    checkin_token: str
    checkin_closed_at: datetime | None
    participants_present: int | None
    created_at: datetime
    checkin_count: int
    plan_id: int
    plan_title: str
    plan_status: str
    plan_is_locked: bool
    plan_duration_sec: int
    plan_item_count: int
    recommendation_set: str


@dataclass(frozen=True)
class LockedSession:
    """A session row locked FOR UPDATE for the rest of the transaction."""

    id: int
    status: str
    starts_at: datetime
    plan_id: int
    checkin_count: int
    participants_present: int | None = None


@dataclass(frozen=True)
class PlanState:
    id: int
    status: str


@dataclass(frozen=True)
class SummaryRow:
    status: str
    participants_present: int | None
    checkin_count: int
    base_count: int
    checkins_exceed_present: bool
    low_energy_count: int
    poor_sleep_count: int


@dataclass(frozen=True)
class DiscomfortRow:
    body_area_id: int
    code: str
    name: str
    count: int


@dataclass(frozen=True)
class ClassExerciseRow:
    id: int
    name: str
    is_symmetric: bool


@dataclass(frozen=True)
class ClassVersionRow:
    exercise: ClassExerciseRow
    reps_count: int
    duration_sec: int


@dataclass(frozen=True)
class ClassItemRow:
    """One item of the concrete plan of a session (v_session_plan)."""

    plan_item_id: int
    phase: str
    position: int
    side: str
    exercise: ClassExerciseRow
    reps_count: int
    duration_sec: int
    replaced_exercise: ClassExerciseRow | None
    alternatives: list[ClassVersionRow]
    keep_in_mind: bool


# accepted alternatives of each item with their duration on the item's side
_ALTERNATIVES = text(
    """
    SELECT sp.plan_item_id, e.id, e.name, e.is_symmetric, a.reps_count,
           kinetune.item_duration_sec(a.reps_count, e.rep_duration_sec, e.is_symmetric, sp.side)
               AS duration_sec
      FROM kinetune.v_session_plan sp
     CROSS JOIN LATERAL unnest(sp.alternative_exercise_ids, sp.alternative_reps_counts)
           WITH ORDINALITY AS a(exercise_id, reps_count, ord)
      JOIN kinetune.exercise e ON e.id = a.exercise_id
     WHERE sp.session_id = :session_id
     ORDER BY sp.seq, a.ord
    """
)


class SessionRepository(Protocol):
    async def list_sessions(
        self, coach_id: int, scope: SessionScope, page: PageParams
    ) -> tuple[list[SessionRow], int]: ...
    async def get_session(self, coach_id: int, session_id: int) -> SessionRow | None: ...
    async def lock_session(self, coach_id: int, session_id: int) -> LockedSession | None: ...
    async def get_plan_state(self, coach_id: int, plan_id: int) -> PlanState | None: ...
    async def create_session(self, coach_id: int, values: dict) -> int: ...
    async def update_session(self, session_id: int, values: dict) -> None: ...
    async def delete_session(self, session_id: int) -> None: ...
    async def group_names(self, coach_id: int, q: str | None) -> list[str]: ...
    async def checkin_count(self, coach_id: int, session_id: int) -> tuple[int, str] | None: ...
    async def checkin_summary(self, session_id: int) -> tuple[SummaryRow, list[DiscomfortRow]]: ...
    async def class_plan(self, session_id: int) -> list[ClassItemRow]: ...
    async def complete_ended(self, coach_id: int, ended_before: datetime) -> int: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


def _sessions_query(coach_id: int) -> tuple[Select, dict[str, ColumnElement]]:
    """The sessions of one coach with their plan and the calculated columns, and those by name."""
    durations = (
        select(
            v_plan_item.c.plan_id,
            func.sum(v_plan_item.c.duration_sec).label("duration_sec"),
            func.count().label("item_count"),
        )
        .group_by(v_plan_item.c.plan_id)
        .subquery()
    )
    checkins = (
        select(Checkin.session_id, func.count().label("checkin_count"))
        .group_by(Checkin.session_id)
        .subquery()
    )
    duration = func.coalesce(durations.c.duration_sec, 0)
    calculated = {
        "ends_at": TrainingSession.starts_at + duration * literal_column("interval '1 second'"),
        "checkin_count": func.coalesce(checkins.c.checkin_count, 0),
        "plan_title": Plan.title,
        "plan_status": Plan.status,
        "plan_is_locked": func.kinetune.plan_is_locked(Plan.id),
        "plan_duration_sec": duration,
        "plan_item_count": func.coalesce(durations.c.item_count, 0),
    }
    stmt = (
        select(TrainingSession, *(column.label(name) for name, column in calculated.items()))
        .join(Plan, Plan.id == TrainingSession.plan_id)
        .outerjoin(durations, durations.c.plan_id == TrainingSession.plan_id)
        .outerjoin(checkins, checkins.c.session_id == TrainingSession.id)
        .where(TrainingSession.coach_id == coach_id)
    )
    return stmt, calculated


def _row(r) -> SessionRow:
    s: TrainingSession = r[0]
    return SessionRow(
        id=s.id,
        group_name=s.group_name,
        starts_at=s.starts_at,
        ends_at=r.ends_at,
        status=s.status,
        checkin_token=s.checkin_token,
        checkin_closed_at=s.checkin_closed_at,
        participants_present=s.participants_present,
        created_at=s.created_at,
        checkin_count=r.checkin_count,
        plan_id=s.plan_id,
        plan_title=r.plan_title,
        plan_status=r.plan_status,
        plan_is_locked=r.plan_is_locked,
        plan_duration_sec=r.plan_duration_sec,
        plan_item_count=r.plan_item_count,
        recommendation_set=s.recommendation_set,
    )


class SqlAlchemySessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_sessions(
        self, coach_id: int, scope: SessionScope, page: PageParams
    ) -> tuple[list[SessionRow], int]:
        stmt, calculated = _sessions_query(coach_id)
        past = or_(TrainingSession.status == SessionStatus.DONE, calculated["ends_at"] < func.now())
        if scope == SessionScope.PAST:
            stmt = stmt.where(past).order_by(TrainingSession.starts_at.desc(), TrainingSession.id.desc())
        else:
            stmt = stmt.where(~past).order_by(TrainingSession.starts_at, TrainingSession.id)
        total = await self._session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        result = await self._session.execute(stmt.limit(page.limit).offset(page.offset))
        return [_row(r) for r in result], total or 0

    async def get_session(self, coach_id: int, session_id: int) -> SessionRow | None:
        """None also for a session of another coach: its existence is not revealed."""
        stmt, _ = _sessions_query(coach_id)
        row = (await self._session.execute(stmt.where(TrainingSession.id == session_id))).first()
        return _row(row) if row else None

    async def lock_session(self, coach_id: int, session_id: int) -> LockedSession | None:
        """Lock the session row first (lock order session -> plan). A check-in locks the row
        FOR SHARE, so the number of check-ins read after this cannot change meanwhile."""
        session = await self._session.scalar(
            select(TrainingSession)
            .where(TrainingSession.id == session_id, TrainingSession.coach_id == coach_id)
            .with_for_update()
        )
        if session is None:
            return None
        count = await self._session.scalar(
            select(func.count()).select_from(Checkin).where(Checkin.session_id == session_id)
        )
        return LockedSession(
            id=session.id,
            status=session.status,
            starts_at=session.starts_at,
            plan_id=session.plan_id,
            checkin_count=count or 0,
            participants_present=session.participants_present,
        )

    async def get_plan_state(self, coach_id: int, plan_id: int) -> PlanState | None:
        row = (
            await self._session.execute(
                select(Plan.id, Plan.status).where(Plan.id == plan_id, Plan.coach_id == coach_id)
            )
        ).first()
        return PlanState(id=row.id, status=row.status) if row else None

    async def create_session(self, coach_id: int, values: dict) -> int:
        return await self._session.scalar(
            insert(TrainingSession).values(coach_id=coach_id, **values).returning(TrainingSession.id)
        )

    async def update_session(self, session_id: int, values: dict) -> None:
        await self._session.execute(
            update(TrainingSession).where(TrainingSession.id == session_id).values(**values)
        )

    async def delete_session(self, session_id: int) -> None:
        await self._session.execute(delete(TrainingSession).where(TrainingSession.id == session_id))

    async def group_names(self, coach_id: int, q: str | None) -> list[str]:
        """Group names of the coach's earlier sessions, the most recently used first. Names that
        differ only in case or spaces are one group, written as in its latest session."""
        key = group_key(TrainingSession.group_name)
        stmt = (
            select(latest_group_name())
            .where(TrainingSession.coach_id == coach_id)
            .group_by(key)
            .order_by(func.max(TrainingSession.starts_at).desc(), key)
            .limit(GROUP_SUGGESTIONS)
        )
        if q:
            stmt = stmt.where(TrainingSession.group_name.ilike(f"%{q}%"))  # bound parameter
        return list(await self._session.scalars(stmt))

    async def checkin_count(self, coach_id: int, session_id: int) -> tuple[int, str] | None:
        row = (
            await self._session.execute(
                select(TrainingSession.status, func.count(Checkin.id).label("count"))
                .outerjoin(Checkin, Checkin.session_id == TrainingSession.id)
                .where(TrainingSession.id == session_id, TrainingSession.coach_id == coach_id)
                .group_by(TrainingSession.id)
            )
        ).first()
        return (row.count, row.status) if row else None

    async def checkin_summary(self, session_id: int) -> tuple[SummaryRow, list[DiscomfortRow]]:
        s = (
            await self._session.execute(
                select(v_checkin_summary).where(v_checkin_summary.c.session_id == session_id)
            )
        ).one()
        areas = await self._session.execute(
            select(v_checkin_discomfort)
            .where(v_checkin_discomfort.c.session_id == session_id)
            .order_by(v_checkin_discomfort.c.body_area_id)
        )
        summary = SummaryRow(
            status=s.status,
            participants_present=s.participants_present,
            checkin_count=s.checkin_count,
            base_count=s.base_count,
            checkins_exceed_present=s.checkins_exceed_present,
            low_energy_count=s.low_energy_count,
            poor_sleep_count=s.poor_sleep_count,
        )
        return summary, [
            DiscomfortRow(
                body_area_id=a.body_area_id,
                code=a.body_area_code,
                name=a.body_area_name,
                count=a.discomfort_count,
            )
            for a in areas
        ]

    async def class_plan(self, session_id: int) -> list[ClassItemRow]:
        """The plan of the class: the plan items with the accepted replacements, alternatives
        and warnings of the session (v_session_plan), in class order."""
        done = Exercise.__table__.alias("done")
        original = Exercise.__table__.alias("original")
        sp = v_session_plan.c
        rows = await self._session.execute(
            select(
                sp.plan_item_id,
                sp.phase,
                sp.position,
                sp.side,
                sp.reps_count,
                sp.duration_sec,
                sp.is_replaced,
                done.c.id.label("exercise_id"),
                done.c.name.label("exercise_name"),
                done.c.is_symmetric.label("exercise_is_symmetric"),
                original.c.id.label("original_id"),
                original.c.name.label("original_name"),
                original.c.is_symmetric.label("original_is_symmetric"),
            )
            .join(done, done.c.id == sp.exercise_id)
            .join(original, original.c.id == sp.original_exercise_id)
            .where(sp.session_id == session_id)
            .order_by(sp.seq)
        )
        alternatives: dict[int, list[ClassVersionRow]] = {}
        for a in await self._session.execute(_ALTERNATIVES, {"session_id": session_id}):
            alternatives.setdefault(a.plan_item_id, []).append(
                ClassVersionRow(ClassExerciseRow(a.id, a.name, a.is_symmetric), a.reps_count, a.duration_sec)
            )
        # accepted warnings: the general advice applies to the item, or to both items of a pair
        warned: set[int] = set()
        for w in await self._session.execute(
            select(Recommendation.plan_item_id, Recommendation.pair_plan_item_id)
            .join(RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id)
            .join(v_used_recommendation, v_used_recommendation.c.id == Recommendation.id)
            .where(
                Recommendation.session_id == session_id,
                Recommendation.is_warning,
                RecommendationDecision.decision == Decision.ACCEPTED,
            )
        ):
            warned.update(i for i in (w.plan_item_id, w.pair_plan_item_id) if i is not None)
        return [
            ClassItemRow(
                plan_item_id=r.plan_item_id,
                phase=r.phase,
                position=r.position,
                side=r.side,
                exercise=ClassExerciseRow(r.exercise_id, r.exercise_name, r.exercise_is_symmetric),
                reps_count=r.reps_count,
                duration_sec=r.duration_sec,
                replaced_exercise=(
                    ClassExerciseRow(r.original_id, r.original_name, r.original_is_symmetric)
                    if r.is_replaced
                    else None
                ),
                alternatives=alternatives.get(r.plan_item_id, []),
                keep_in_mind=r.plan_item_id in warned,
            )
            for r in rows
        ]

    async def complete_ended(self, coach_id: int, ended_before: datetime) -> int:
        """reviewed -> done for the coach's sessions whose planned end is before ended_before
        (the automatic "Finish class"). Sessions still open or closed are never changed."""
        stmt, calculated = _sessions_query(coach_id)
        ended = (
            stmt.with_only_columns(TrainingSession.id)
            .where(TrainingSession.status == SessionStatus.REVIEWED, calculated["ends_at"] < ended_before)
            .scalar_subquery()
        )
        result = await self._session.execute(
            update(TrainingSession)
            .where(TrainingSession.id.in_(ended))
            .values(status=SessionStatus.DONE)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount or 0

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()
