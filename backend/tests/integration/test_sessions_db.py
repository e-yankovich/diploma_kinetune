"""Sessions against a real PostgreSQL database with the test data and the triggers.

Skipped unless TEST_DATABASE=1. Every test runs in one outer transaction that
is rolled back at the end (see test_plan_builder_db.py), so the test data
never changes. Test data (docs/database/test_data.md §2.3), coach 2:
S2 reviewed in 30 min, S3 closed in 45 min (7 check-ins, 5 present),
S4 open in 2 days (2 check-ins); S1, S5, S6 done; S7 belongs to coach 3.
"""

import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.error_handlers import sqlstate
from app.core.errors import (
    NotFoundError,
    PlanNotReadyError,
    SessionDateFixedError,
    SessionHasCheckinsError,
    SessionNotEditableError,
)
from app.repositories.recommendation_repository import SqlAlchemyRecommendationRepository
from app.repositories.session_repository import SqlAlchemySessionRepository
from app.schemas.pagination import PageParams
from app.schemas.session import SessionCreate, SessionScope, SessionUpdate
from app.services.recommendation_service import RecommendationService
from app.services.session_service import SessionService
from tests.integration.test_plan_builder_db import rolled_back

COACH_ID = 2

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def service_for(session) -> tuple[SessionService, SqlAlchemySessionRepository]:
    repo = SqlAlchemySessionRepository(session)
    recommendations = RecommendationService(SqlAlchemyRecommendationRepository(session), repo)
    return SessionService(repo, recommendations), repo


def in_days(days: int, hour: int = 18) -> datetime:
    moment = datetime.now(UTC) + timedelta(days=days)
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0)


def test_upcoming_and_past_sessions_of_the_coach():
    async def test(session):
        service, _ = service_for(session)
        upcoming = await service.list_sessions(COACH_ID, SessionScope.UPCOMING, PageParams())
        past = await service.list_sessions(COACH_ID, SessionScope.PAST, PageParams())
        assert [s.id for s in upcoming.items] == [2, 3, 4]  # soonest first
        assert [s.id for s in past.items] == [6, 5, 1]  # latest first; not S7 of coach 3
        assert (upcoming.total, past.total) == (3, 3)
        s2, s3, s4 = upcoming.items
        assert s2.display_status == "ready"
        assert s4.display_status == "scheduled"
        assert s3.checkin_count == 7 and s3.plan.title == "Back care"
        assert s3.ends_at - s3.starts_at == timedelta(seconds=s3.plan.duration_sec)
        assert all(s.display_status == "completed" for s in past.items)
        page = await service.list_sessions(COACH_ID, SessionScope.UPCOMING, PageParams(limit=1, offset=1))
        assert [s.id for s in page.items] == [3] and page.total == 3

    rolled_back(test)


def test_detail_count_summary_and_groups():
    async def test(session):
        service, _ = service_for(session)
        s3 = await service.get_session(COACH_ID, 3)
        assert (s3.status, s3.participants_present, s3.checkin_count) == ("closed", 5, 7)
        assert s3.checkin_token.startswith("test_session_03_")
        with pytest.raises(NotFoundError):
            await service.get_session(COACH_ID, 7)  # another coach

        count = await service.checkin_count(COACH_ID, 4)
        assert (count.count, count.status) == (2, "open")

        summary = await service.checkin_summary(COACH_ID, 3)
        # more check-ins than present: the base is the number of check-ins (US3.5 AC2)
        assert (summary.base_count, summary.checkins_exceed_present) == (7, True)
        form_areas = await session.scalar(text("SELECT count(*) FROM kinetune.body_area WHERE is_in_checkin"))
        assert len(summary.discomfort) == form_areas
        assert next(d for d in summary.discomfort if d.code == "lower_back").count == 3

        groups = await service.group_names(COACH_ID, None)
        assert "Tuesday evening" in groups and "Former group" not in groups
        assert await service.group_names(COACH_ID, "BACK") == ["Back care group"]

    rolled_back(test)


def test_create_close_and_the_plan_lock():
    async def test(session):
        service, _ = service_for(session)
        created = await service.create_session(
            COACH_ID, SessionCreate(plan_id=6, group_name="Evening flow", starts_at=in_days(3))
        )
        assert (created.status, created.display_status, created.checkin_count) == ("open", "scheduled", 0)
        assert len(created.checkin_token) == 43
        locked = select(func.kinetune.plan_is_locked(6))
        assert await session.scalar(locked) is False  # an open session does not lock the plan

        closed = await service.close_checkin(COACH_ID, created.id, 6)
        assert (closed.status, closed.participants_present) == ("closed", 6)
        assert closed.checkin_closed_at is not None
        assert await session.scalar(locked) is True

        changed = await service.update_session(COACH_ID, created.id, SessionUpdate(participants_present=7))
        assert changed.participants_present == 7
        with pytest.raises(SessionNotEditableError):
            await service.delete_session(COACH_ID, created.id)

        with pytest.raises(PlanNotReadyError):
            await service.create_session(
                COACH_ID, SessionCreate(plan_id=4, group_name="G", starts_at=in_days(3))
            )  # plan 4 is a draft

    rolled_back(test)


def test_edit_and_delete_rules_also_hold_in_the_database():
    async def test(session):
        service, repo = service_for(session)
        s4 = await service.get_session(COACH_ID, 4)  # open, 2 check-ins
        same_day = s4.starts_at + timedelta(hours=1)
        assert (
            await service.update_session(COACH_ID, 4, SessionUpdate(starts_at=same_day))
        ).starts_at == same_day
        with pytest.raises(SessionDateFixedError):
            await service.update_session(
                COACH_ID, 4, SessionUpdate(starts_at=s4.starts_at + timedelta(days=1))
            )
        with pytest.raises(SessionHasCheckinsError):
            await service.delete_session(COACH_ID, 4)

        # the triggers refuse the same changes when the service is bypassed
        for write in (
            lambda: repo.update_session(4, {"starts_at": s4.starts_at + timedelta(days=1)}),
            lambda: repo.delete_session(4),
            lambda: repo.update_session(3, {"group_name": "Other"}),  # closed
        ):
            savepoint = await session.begin_nested()
            with pytest.raises(DBAPIError) as err:
                await write()
            assert sqlstate(err.value) == "P0001"
            await savepoint.rollback()

    rolled_back(test)
