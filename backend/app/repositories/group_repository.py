"""Data access for the group history (US6.2).

A group is the free text label of a session, not a table. Names that differ only
in letter case or spaces are one group: group_key() is the only place with this
rule. Every query is limited to the completed classes of one coach and reads the
check-ins only through the aggregated views (US3.4). Nothing is written here.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import Exercise
from app.models.plan import Plan, PlanItem
from app.models.recommendation import Recommendation, RecommendationDecision, v_used_recommendation
from app.models.session import TrainingSession, v_checkin_discomfort, v_checkin_summary
from app.schemas.pagination import PageParams
from app.schemas.recommendation import Decision
from app.schemas.session import SessionStatus


@dataclass(frozen=True)
class GroupRow:
    group_name: str
    class_count: int
    last_class_at: datetime | None
    next_session_at: datetime | None


@dataclass(frozen=True)
class GroupTotalsRow:
    group_name: str | None  # None: no completed class
    class_count: int
    average_present: float | None
    checkin_total: int
    base_total: int


@dataclass(frozen=True)
class GroupAreaRow:
    body_area_id: int
    code: str
    name: str
    count: int


@dataclass(frozen=True)
class RecentFactorsRow:
    """In how many of the recent classes with check-ins each factor was reported."""

    class_count: int
    low_energy: int
    poor_sleep: int
    areas: list[GroupAreaRow]


@dataclass(frozen=True)
class AcceptedRow:
    form: str
    is_warning: bool
    exercise_name: str
    candidate_name: str | None


@dataclass(frozen=True)
class GroupSessionRow:
    id: int
    starts_at: datetime
    plan_id: int
    plan_title: str
    participants_present: int
    checkin_count: int
    base_count: int
    low_energy_count: int
    poor_sleep_count: int
    areas: list[GroupAreaRow]
    accepted: list[AcceptedRow]


class GroupRepository(Protocol):
    async def list_groups(
        self, coach_id: int, now: datetime, page: PageParams
    ) -> tuple[list[GroupRow], int]: ...
    async def totals(self, coach_id: int, group_name: str) -> GroupTotalsRow: ...
    async def recent_factors(self, coach_id: int, group_name: str, classes: int) -> RecentFactorsRow: ...
    async def list_sessions(
        self, coach_id: int, group_name: str, page: PageParams
    ) -> tuple[list[GroupSessionRow], int]: ...


def group_key(name) -> ColumnElement[str]:
    """The name in lower case with single spaces: what makes two labels the same group."""
    return func.lower(func.btrim(func.regexp_replace(name, r"\s+", " ", "g")))


def latest_group_name() -> ColumnElement[str]:
    """In a query grouped by group_key(): the name as written in the latest session."""
    return func.array_agg(aggregate_order_by(TrainingSession.group_name, TrainingSession.starts_at.desc()))[1]


def _completed(coach_id: int, group_name: str) -> tuple[ColumnElement[bool], ...]:
    return (
        TrainingSession.coach_id == coach_id,
        TrainingSession.status == SessionStatus.DONE,
        group_key(TrainingSession.group_name) == group_key(group_name),
    )


class SqlAlchemyGroupRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_groups(self, coach_id: int, now: datetime, page: PageParams) -> tuple[list[GroupRow], int]:
        """Every group of the coach's sessions, also without completed classes; the most
        recently used first (the same order as the suggestions of the session form)."""
        s = TrainingSession
        key = group_key(s.group_name)
        done = s.status == SessionStatus.DONE
        own = s.coach_id == coach_id
        total = await self._session.scalar(select(func.count(func.distinct(key))).where(own))
        rows = await self._session.execute(
            select(
                latest_group_name().label("group_name"),
                func.count().filter(done).label("class_count"),
                func.max(s.starts_at).filter(done).label("last_class_at"),
                func.min(s.starts_at).filter(~done, s.starts_at >= now).label("next_session_at"),
            )
            .where(own)
            .group_by(key)
            .order_by(func.max(s.starts_at).desc(), key)
            .limit(page.limit)
            .offset(page.offset)
        )
        return [
            GroupRow(r.group_name, r.class_count, r.last_class_at, r.next_session_at) for r in rows
        ], total or 0

    async def totals(self, coach_id: int, group_name: str) -> GroupTotalsRow:
        counts = v_checkin_summary.c
        latest_name = (
            select(TrainingSession.group_name)
            .where(*_completed(coach_id, group_name))
            .order_by(TrainingSession.starts_at.desc(), TrainingSession.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        row = (
            await self._session.execute(
                select(
                    latest_name.label("group_name"),
                    func.count().label("class_count"),
                    func.avg(TrainingSession.participants_present).label("average_present"),
                    func.coalesce(func.sum(counts.checkin_count), 0).label("checkin_total"),
                    func.coalesce(func.sum(counts.base_count), 0).label("base_total"),
                )
                .select_from(TrainingSession)
                .join(v_checkin_summary, counts.session_id == TrainingSession.id)
                .where(*_completed(coach_id, group_name))
            )
        ).one()
        return GroupTotalsRow(
            group_name=row.group_name,
            class_count=row.class_count,
            average_present=None if row.average_present is None else float(row.average_present),
            checkin_total=int(row.checkin_total),
            base_total=int(row.base_total),
        )

    async def recent_factors(self, coach_id: int, group_name: str, classes: int) -> RecentFactorsRow:
        counts = v_checkin_summary.c
        recent = (
            await self._session.execute(
                select(counts.session_id, counts.low_energy_count, counts.poor_sleep_count)
                .join(TrainingSession, TrainingSession.id == counts.session_id)
                .where(*_completed(coach_id, group_name), counts.checkin_count > 0)
                .order_by(TrainingSession.starts_at.desc(), TrainingSession.id.desc())
                .limit(classes)
            )
        ).all()
        area = v_checkin_discomfort.c
        areas = await self._session.execute(
            select(area.body_area_id, area.body_area_code, area.body_area_name, func.count().label("classes"))
            .where(area.session_id.in_([r.session_id for r in recent]), area.discomfort_count > 0)
            .group_by(area.body_area_id, area.body_area_code, area.body_area_name)
            .order_by(area.body_area_id)
        )
        return RecentFactorsRow(
            class_count=len(recent),
            low_energy=sum(r.low_energy_count > 0 for r in recent),
            poor_sleep=sum(r.poor_sleep_count > 0 for r in recent),
            areas=[
                GroupAreaRow(a.body_area_id, a.body_area_code, a.body_area_name, a.classes) for a in areas
            ],
        )

    async def list_sessions(
        self, coach_id: int, group_name: str, page: PageParams
    ) -> tuple[list[GroupSessionRow], int]:
        """Completed classes, the latest first, with their counts and accepted recommendations."""
        completed = _completed(coach_id, group_name)
        total = await self._session.scalar(
            select(func.count()).select_from(TrainingSession).where(*completed)
        )
        counts = v_checkin_summary.c
        rows = (
            await self._session.execute(
                select(
                    TrainingSession.id,
                    TrainingSession.starts_at,
                    TrainingSession.participants_present,
                    Plan.id.label("plan_id"),
                    Plan.title.label("plan_title"),
                    counts.checkin_count,
                    counts.base_count,
                    counts.low_energy_count,
                    counts.poor_sleep_count,
                )
                .join(Plan, Plan.id == TrainingSession.plan_id)
                .join(v_checkin_summary, counts.session_id == TrainingSession.id)
                .where(*completed)
                .order_by(TrainingSession.starts_at.desc(), TrainingSession.id.desc())
                .limit(page.limit)
                .offset(page.offset)
            )
        ).all()
        ids = [r.id for r in rows]
        areas = await self._areas(ids)
        accepted = await self._accepted(ids)
        return [
            GroupSessionRow(
                id=r.id,
                starts_at=r.starts_at,
                plan_id=r.plan_id,
                plan_title=r.plan_title,
                participants_present=r.participants_present,
                checkin_count=r.checkin_count,
                base_count=r.base_count,
                low_energy_count=r.low_energy_count,
                poor_sleep_count=r.poor_sleep_count,
                areas=areas[r.id],
                accepted=accepted[r.id],
            )
            for r in rows
        ], total or 0

    async def _areas(self, session_ids: list[int]) -> dict[int, list[GroupAreaRow]]:
        area = v_checkin_discomfort.c
        found: dict[int, list[GroupAreaRow]] = defaultdict(list)
        for a in await self._session.execute(
            select(v_checkin_discomfort)
            .where(area.session_id.in_(session_ids), area.discomfort_count > 0)
            .order_by(area.session_id, area.body_area_id)
        ):
            found[a.session_id].append(
                GroupAreaRow(a.body_area_id, a.body_area_code, a.body_area_name, a.discomfort_count)
            )
        return found

    async def _accepted(self, session_ids: list[int]) -> dict[int, list[AcceptedRow]]:
        """Accepted recommendations in class order; a left/right pair is one recommendation."""
        original = Exercise.__table__.alias("original")
        candidate = Exercise.__table__.alias("candidate")
        found: dict[int, list[AcceptedRow]] = defaultdict(list)
        for r in await self._session.execute(
            select(
                Recommendation.session_id,
                Recommendation.form,
                Recommendation.is_warning,
                original.c.name.label("exercise_name"),
                candidate.c.name.label("candidate_name"),
            )
            .join(RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id)
            .join(v_used_recommendation, v_used_recommendation.c.id == Recommendation.id)
            .join(PlanItem, PlanItem.id == Recommendation.plan_item_id)
            .join(original, original.c.id == PlanItem.exercise_id)
            .outerjoin(candidate, candidate.c.id == Recommendation.candidate_exercise_id)
            .where(
                Recommendation.session_id.in_(session_ids),
                RecommendationDecision.decision == Decision.ACCEPTED,
            )
            .order_by(Recommendation.session_id, PlanItem.phase, PlanItem.position, Recommendation.id)
        ):
            found[r.session_id].append(AcceptedRow(r.form, r.is_warning, r.exercise_name, r.candidate_name))
        return found
