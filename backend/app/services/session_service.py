"""Business logic of sessions (classes) and the coach's view of check-ins (US3.1–US3.5).

Life cycle (decided 10 Dec 2026, revised 15 Dec 2026): open -> closed -> reviewed -> done.
- A session uses a ready plan (status reviewed, locked plans too).
- The check-in link works from the creation of the session until the coach
  closes the check-in (decided 15 Dec 2026, replaces the 60–10 minute window).
- Plan, group and time change only while the check-in is open; after the first
  check-in the date is fixed (the time can move within the same studio day).
- A session is deleted only while open and without check-ins.
- Closing the check-in needs the number of participants present and a ready plan;
  the number can change only while the session is closed.
- The recommendations (BR9–BR11) are calculated in the same transaction as the
  closed check-in (T2), and again when the number present changes (T10).
- reviewed -> done by "Finish class" (cannot be undone), or automatically 15 minutes
  after the planned end; the automatic step is applied when the coach's sessions are
  read (no scheduler). Sessions still open or closed after the end are not changed.
  A class without check-ins is finished from open with the number present: open ->
  closed -> reviewed -> done in one transaction.
The database triggers check the same rules (migration 0006) and stay the final
guarantee; the service checks first to answer with a clear error code.
"""

import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.core.errors import (
    AiSetMissingError,
    CheckinClosedError,
    DecisionsExistError,
    InvalidValueError,
    NotFoundError,
    PlanNotReadyError,
    RecommendationsUndecidedError,
    SessionDateFixedError,
    SessionHasCheckinsError,
    SessionNotEditableError,
)
from app.core.studio import studio_date
from app.repositories.session_repository import (
    ClassExerciseRow,
    LockedSession,
    SessionRepository,
    SessionRow,
)
from app.schemas.pagination import Page, PageParams
from app.schemas.plan import PlanStatus
from app.schemas.plan import display_status as plan_display_status
from app.schemas.session import (
    CheckinCount,
    CheckinSummary,
    ClassExercise,
    ClassItem,
    ClassVersion,
    DiscomfortCount,
    PreparationFinishResult,
    RecommendationSet,
    SessionClassPlan,
    SessionCreate,
    SessionDetail,
    SessionDisplayStatus,
    SessionPlan,
    SessionScope,
    SessionStatus,
    SessionSummary,
    SessionUpdate,
)
from app.services.recommendation_service import RecommendationService

MAX_DAYS_AHEAD = 366
# a ready class becomes done by itself this long after its planned end (decided 10 Dec 2026)
AUTO_COMPLETE_AFTER = timedelta(minutes=15)
TOKEN_BYTES = 32  # 43 URL-safe characters (the database checks the format)


def new_checkin_token() -> str:
    """A random, unguessable part of the participant link (not linked to any person)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def session_display_status(row: SessionRow, now: datetime) -> SessionDisplayStatus:
    status = SessionStatus(row.status)
    if status == SessionStatus.DONE:
        return SessionDisplayStatus.COMPLETED
    if status == SessionStatus.REVIEWED:
        return SessionDisplayStatus.READY
    if row.ends_at < now:
        # still open or closed after the planned end: the platform never decides for the coach
        return SessionDisplayStatus.NOT_COMPLETED
    if status == SessionStatus.CLOSED:
        return SessionDisplayStatus.CHECKIN_CLOSED
    if studio_date(row.starts_at) == studio_date(now):
        return SessionDisplayStatus.CHECKIN_OPEN
    return SessionDisplayStatus.SCHEDULED


def _summary_fields(row: SessionRow, now: datetime) -> dict:
    return {
        "id": row.id,
        "group_name": row.group_name,
        "starts_at": row.starts_at,
        "ends_at": row.ends_at,
        "status": row.status,
        "display_status": session_display_status(row, now),
        "checkin_count": row.checkin_count,
        "plan": SessionPlan(
            id=row.plan_id,
            title=row.plan_title,
            status=row.plan_status,
            display_status=plan_display_status(row.plan_status, row.plan_is_locked),
            duration_sec=row.plan_duration_sec,
            item_count=row.plan_item_count,
        ),
    }


class SessionService:
    def __init__(
        self,
        repository: SessionRepository,
        recommendations: RecommendationService,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._repo = repository
        self._recommendations = recommendations
        self._now = clock

    # ---- reading ----

    async def list_sessions(
        self, coach_id: int, scope: SessionScope, page: PageParams
    ) -> Page[SessionSummary]:
        await self.complete_ended(coach_id)
        rows, total = await self._repo.list_sessions(coach_id, scope, page)
        now = self._now()
        return Page[SessionSummary](
            items=[SessionSummary(**_summary_fields(r, now)) for r in rows],
            total=total,
            limit=page.limit,
            offset=page.offset,
        )

    async def get_session(self, coach_id: int, session_id: int) -> SessionDetail:
        await self.complete_ended(coach_id)
        row = await self._repo.get_session(coach_id, session_id)
        if row is None:
            # the same answer for a session of another coach: its existence is not revealed
            raise NotFoundError(f"Session {session_id} does not exist")
        return SessionDetail(
            **_summary_fields(row, self._now()),
            checkin_token=row.checkin_token,
            checkin_closed_at=row.checkin_closed_at,
            participants_present=row.participants_present,
            recommendation_set=row.recommendation_set,
            created_at=row.created_at,
        )

    async def group_names(self, coach_id: int, q: str | None) -> list[str]:
        return await self._repo.group_names(coach_id, q)

    async def checkin_count(self, coach_id: int, session_id: int) -> CheckinCount:
        found = await self._repo.checkin_count(coach_id, session_id)
        if found is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        count, status = found
        return CheckinCount(count=count, status=status)

    async def checkin_summary(self, coach_id: int, session_id: int) -> CheckinSummary:
        if await self._repo.get_session(coach_id, session_id) is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        summary, areas = await self._repo.checkin_summary(session_id)
        return CheckinSummary(
            session_id=session_id,
            status=summary.status,
            checkin_count=summary.checkin_count,
            participants_present=summary.participants_present,
            base_count=summary.base_count,
            checkins_exceed_present=summary.checkins_exceed_present,
            low_energy_count=summary.low_energy_count,
            poor_sleep_count=summary.poor_sleep_count,
            discomfort=[
                DiscomfortCount(body_area_id=a.body_area_id, code=a.code, name=a.name, count=a.count)
                for a in areas
            ],
        )

    async def class_plan(self, coach_id: int, session_id: int) -> SessionClassPlan:
        """The plan of the class with the coach's decisions (US5.2), in any session status."""
        session = await self.get_session(coach_id, session_id)

        def exercise(e: ClassExerciseRow) -> ClassExercise:
            return ClassExercise(id=e.id, name=e.name, is_symmetric=e.is_symmetric)

        items = [
            ClassItem(
                plan_item_id=r.plan_item_id,
                phase=r.phase,
                position=r.position,
                side=r.side,
                exercise=exercise(r.exercise),
                reps_count=r.reps_count,
                duration_sec=r.duration_sec,
                replaced_exercise=exercise(r.replaced_exercise) if r.replaced_exercise else None,
                alternatives=[
                    ClassVersion(
                        exercise=exercise(a.exercise), reps_count=a.reps_count, duration_sec=a.duration_sec
                    )
                    for a in r.alternatives
                ],
                keep_in_mind=r.keep_in_mind,
            )
            for r in await self._repo.class_plan(session_id)
        ]
        return SessionClassPlan(
            session_id=session_id,
            status=session.status,
            duration_sec=sum(i.duration_sec for i in items),
            items=items,
        )

    # ---- writes ----

    async def create_session(self, coach_id: int, data: SessionCreate) -> SessionDetail:
        await self._ready_plan(coach_id, data.plan_id)
        self._check_start(data.starts_at)
        session_id = await self._repo.create_session(
            coach_id,
            {
                "plan_id": data.plan_id,
                "group_name": data.group_name,
                "starts_at": data.starts_at,
                "checkin_token": new_checkin_token(),
            },
        )
        await self._repo.commit()
        return await self.get_session(coach_id, session_id)

    async def update_session(self, coach_id: int, session_id: int, data: SessionUpdate) -> SessionDetail:
        session = await self._locked(coach_id, session_id)
        sent = data.model_fields_set - {"confirm_recalculation"}
        changes = data.model_dump(include=sent, exclude_none=True)
        if sent - set(changes):
            # null is not a value here: every field of a session is required
            field = next(iter(sent - set(changes)))
            raise InvalidValueError(f"body.{field}", "Must not be null")
        status = SessionStatus(session.status)
        details = {k: v for k, v in changes.items() if k != "participants_present"}
        if details and status != SessionStatus.OPEN:
            raise SessionNotEditableError(
                f"Session {session_id} can be changed only while the check-in is open"
            )
        if "participants_present" in changes and status != SessionStatus.CLOSED:
            raise SessionNotEditableError(
                f"Participants present of session {session_id} can change only after the check-in "
                "is closed and before the preparation is finished"
            )
        if "plan_id" in details and details["plan_id"] != session.plan_id:
            await self._ready_plan(coach_id, details["plan_id"])
        if "starts_at" in details:
            self._check_new_start(session, details["starts_at"])
        new_present = changes.get("participants_present", session.participants_present)
        recalculate = new_present != session.participants_present
        if (
            recalculate
            and not data.confirm_recalculation
            and await self._recommendations.has_decisions(session_id)
        ):
            raise DecisionsExistError(session_id)
        if changes:
            await self._repo.update_session(session_id, changes)
            if recalculate:
                # a new base: all recommendations again, the old ones and their decisions go (T10)
                await self._recommendations.recalculate(session_id, session.plan_id)
            await self._repo.commit()
        return await self.get_session(coach_id, session_id)

    async def delete_session(self, coach_id: int, session_id: int) -> None:
        session = await self._locked(coach_id, session_id)
        if session.status != SessionStatus.OPEN:
            raise SessionNotEditableError(
                f"Session {session_id} cannot be deleted: its check-in is closed (class history)"
            )
        if session.checkin_count > 0:
            raise SessionHasCheckinsError(session_id)
        await self._repo.delete_session(session_id)
        await self._repo.commit()

    async def close_checkin(self, coach_id: int, session_id: int, participants_present: int) -> SessionDetail:
        """Close the check-in (open -> closed) with the number of participants present (US3.5).

        Fewer participants than check-ins is allowed: the shares are then counted from the
        check-ins and the coach sees a warning (US3.5 AC2; the summary says so).
        """
        session = await self._locked(coach_id, session_id)
        if session.status != SessionStatus.OPEN:
            raise CheckinClosedError(session_id)
        await self._ready_plan(coach_id, session.plan_id)
        await self._repo.update_session(
            session_id, {"status": SessionStatus.CLOSED.value, "participants_present": participants_present}
        )
        # the check-ins cannot change any more (§3.4): the recommendations in the same transaction (T2)
        await self._recommendations.generate(session_id, session.plan_id)
        await self._repo.commit()
        return await self.get_session(coach_id, session_id)

    async def finish_preparation(
        self,
        coach_id: int,
        session_id: int,
        confirm_warnings: bool,
        which: RecommendationSet = RecommendationSet.RULES,
    ) -> PreparationFinishResult:
        """closed -> reviewed ("Finish preparation" = the class starts) with one set of
        recommendations, Rules or AI. Every recommendation of this set needs a
        decision (DQ32), then the concrete plan is checked by BR1–BR8 once more (a safety net). New
        warnings keep the session closed until the coach confirms them ("Finish anyway"). From now
        on the decisions and the number present are fixed."""
        session = await self._locked(coach_id, session_id)
        status = SessionStatus(session.status)
        if status == SessionStatus.OPEN:
            raise SessionNotEditableError(f"Close the check-in of session {session_id} first")
        if status != SessionStatus.CLOSED:
            raise SessionNotEditableError(f"The preparation of session {session_id} is already finished")
        if which == RecommendationSet.AI and not await self._recommendations.has_ai_set(session_id):
            raise AiSetMissingError(session_id)
        undecided = await self._recommendations.undecided_count(session_id, which)
        if undecided:
            raise RecommendationsUndecidedError(undecided)
        # first the set: the concrete plan checked below is made of its accepted recommendations.
        # Saved only if the preparation is finished here
        await self._repo.update_session(session_id, {"recommendation_set": which.value})
        warnings = await self._recommendations.new_session_warnings(session_id, session.plan_id)
        if not warnings or confirm_warnings:
            await self._repo.update_session(session_id, {"status": SessionStatus.REVIEWED.value})
            await self._repo.commit()
        else:
            await self._repo.rollback()
        return PreparationFinishResult(
            session=await self.get_session(coach_id, session_id), warnings=warnings
        )

    async def finish_class(
        self, coach_id: int, session_id: int, participants_present: int | None
    ) -> SessionDetail:
        """ "Finish class": reviewed -> done; cannot be undone. A class without check-ins
        that is still open needs the number present and goes open -> closed -> reviewed -> done
        in this one transaction (no check-ins, so no recommendations to decide)."""
        session = await self._locked(coach_id, session_id)
        status = SessionStatus(session.status)
        if status == SessionStatus.DONE:
            raise SessionNotEditableError(f"Session {session_id} is already completed")
        if status == SessionStatus.CLOSED:
            raise SessionNotEditableError(f"Finish the preparation of session {session_id} first")
        if status == SessionStatus.OPEN and session.checkin_count > 0:
            raise SessionNotEditableError(
                f"Session {session_id} has check-ins: close the check-in and prepare the class first"
            )
        if status == SessionStatus.OPEN:
            if participants_present is None:
                raise InvalidValueError("body.participants_present", "Required for a class without check-ins")
            await self._ready_plan(coach_id, session.plan_id)
            await self._repo.update_session(
                session_id,
                {"status": SessionStatus.CLOSED.value, "participants_present": participants_present},
            )
            await self._repo.update_session(session_id, {"status": SessionStatus.REVIEWED.value})
        elif participants_present is not None:
            raise InvalidValueError(
                "body.participants_present",
                "Only for a class without check-ins; the number present is already entered",
            )
        await self._repo.update_session(session_id, {"status": SessionStatus.DONE.value})
        await self._repo.commit()
        return await self.get_session(coach_id, session_id)

    # ---- helpers ----

    async def complete_ended(self, coach_id: int) -> None:
        """The automatic "Finish class": ready classes 15 minutes after their planned end."""
        if await self._repo.complete_ended(coach_id, self._now() - AUTO_COMPLETE_AFTER):
            await self._repo.commit()

    async def _locked(self, coach_id: int, session_id: int) -> LockedSession:
        session = await self._repo.lock_session(coach_id, session_id)
        if session is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        return session

    async def _ready_plan(self, coach_id: int, plan_id: int) -> None:
        plan = await self._repo.get_plan_state(coach_id, plan_id)
        if plan is None:
            raise InvalidValueError("body.plan_id", f"Plan {plan_id} does not exist")
        if plan.status != PlanStatus.REVIEWED:
            raise PlanNotReadyError(plan_id)

    def _check_start(self, starts_at: datetime) -> None:
        """A class on a past day cannot be created or moved there; at most a year ahead."""
        now = self._now()
        if studio_date(starts_at) < studio_date(now):
            raise InvalidValueError("body.starts_at", "The date must not be in the past")
        if starts_at > now + timedelta(days=MAX_DAYS_AHEAD):
            raise InvalidValueError("body.starts_at", f"The date must be within {MAX_DAYS_AHEAD} days")

    def _check_new_start(self, session: LockedSession, starts_at: datetime) -> None:
        if starts_at == session.starts_at:
            return
        self._check_start(starts_at)
        if session.checkin_count > 0 and studio_date(starts_at) != studio_date(session.starts_at):
            raise SessionDateFixedError(session.id)
