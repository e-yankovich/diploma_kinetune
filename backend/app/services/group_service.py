"""Business logic of the group history (US6.2, decided 28 Dec 2026).

- A group is the free text label of its sessions; letter case and spaces do not matter.
- Only completed classes (status done) count: a class the coach has not finished
  would distort the picture.
- "What repeats" is counted in the latest RECENT_CLASSES classes with check-ins: old
  complaints say little about the group now, and a class without check-ins says nothing.
- Counts of the group only, never a single answer (US3.4, LR1). The feedback ratings of
  US6.2 come with the participant feedback (E6, after the MVP).
"""

from collections.abc import Callable
from datetime import UTC, datetime

from app.repositories.group_repository import AcceptedRow, GroupAreaRow, GroupRepository
from app.schemas.group import (
    AcceptedChange,
    AcceptedChangeKind,
    GroupFactor,
    GroupFactorKind,
    GroupListItem,
    GroupSession,
    GroupSessionPlan,
    GroupSummary,
)
from app.schemas.pagination import Page, PageParams
from app.schemas.session import DiscomfortCount
from app.services.session_service import SessionService

RECENT_CLASSES = 10


def _change(row: AcceptedRow) -> AcceptedChange:
    kind = AcceptedChangeKind.ADVICE if row.is_warning else AcceptedChangeKind(row.form)
    return AcceptedChange(kind=kind, exercise_name=row.exercise_name, new_exercise_name=row.candidate_name)


def _discomfort(area: GroupAreaRow) -> DiscomfortCount:
    return DiscomfortCount(body_area_id=area.body_area_id, code=area.code, name=area.name, count=area.count)


class GroupService:
    def __init__(
        self,
        repository: GroupRepository,
        sessions: SessionService,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._now = clock
        self._repo = repository
        self._sessions = sessions

    async def list_groups(self, coach_id: int, page: PageParams) -> Page[GroupListItem]:
        await self._sessions.complete_ended(coach_id)
        rows, total = await self._repo.list_groups(coach_id, self._now(), page)
        return Page[GroupListItem](
            items=[
                GroupListItem(
                    group_name=r.group_name,
                    class_count=r.class_count,
                    last_class_at=r.last_class_at,
                    next_session_at=r.next_session_at,
                )
                for r in rows
            ],
            total=total,
            limit=page.limit,
            offset=page.offset,
        )

    async def summary(self, coach_id: int, group_name: str) -> GroupSummary:
        """Zero classes for an unknown name: the label exists only in the sessions."""
        await self._sessions.complete_ended(coach_id)
        totals = await self._repo.totals(coach_id, group_name)
        recent = await self._repo.recent_factors(coach_id, group_name, RECENT_CLASSES)
        factors = [
            GroupFactor(
                factor=GroupFactorKind.DISCOMFORT,
                body_area_id=a.body_area_id,
                name=a.name,
                class_count=a.count,
            )
            for a in recent.areas
        ]
        for kind, count in (
            (GroupFactorKind.LOW_ENERGY, recent.low_energy),
            (GroupFactorKind.POOR_SLEEP, recent.poor_sleep),
        ):
            if count:
                factors.append(GroupFactor(factor=kind, body_area_id=None, name=None, class_count=count))
        factors.sort(key=lambda f: -f.class_count)  # stable: ties keep the order of the form
        average = totals.average_present
        return GroupSummary(
            group_name=totals.group_name or group_name,
            class_count=totals.class_count,
            average_present=None if average is None else round(average, 1),
            checkin_share=round(totals.checkin_total / totals.base_total, 3) if totals.base_total else None,
            recent_class_count=recent.class_count,
            factors=factors,
        )

    async def list_sessions(self, coach_id: int, group_name: str, page: PageParams) -> Page[GroupSession]:
        await self._sessions.complete_ended(coach_id)
        rows, total = await self._repo.list_sessions(coach_id, group_name, page)
        return Page[GroupSession](
            items=[
                GroupSession(
                    id=r.id,
                    starts_at=r.starts_at,
                    plan=GroupSessionPlan(id=r.plan_id, title=r.plan_title),
                    participants_present=r.participants_present,
                    checkin_count=r.checkin_count,
                    base_count=r.base_count,
                    low_energy_count=r.low_energy_count,
                    poor_sleep_count=r.poor_sleep_count,
                    discomfort=[_discomfort(a) for a in r.areas],
                    accepted_changes=[_change(a) for a in r.accepted],
                )
                for r in rows
            ],
            total=total,
            limit=page.limit,
            offset=page.offset,
        )
