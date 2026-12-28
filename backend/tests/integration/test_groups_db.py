"""Group history on PostgreSQL with the test data (docs/database/test_data.md §2.3).

Coach 2, "Tuesday evening": S1 (14 days ago, 8 present, 6 check-ins, knee 4) and
S5 (7 days ago, 6 and 6, poor sleep 2). "Back care group": S6 done without check-ins,
S3 still closed. S7 "Former group" belongs to coach 3.
"""

import os

import pytest
from sqlalchemy import text

from app.repositories.group_repository import SqlAlchemyGroupRepository
from app.schemas.pagination import PageParams
from app.schemas.session import SessionCreate
from app.services.group_service import GroupService
from tests.integration.test_plan_builder_db import rolled_back
from tests.integration.test_sessions_db import COACH_ID, in_days
from tests.integration.test_sessions_db import service_for as sessions_for

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def service_for(session) -> GroupService:
    return GroupService(SqlAlchemyGroupRepository(session), sessions_for(session)[0])


def test_summary_counts_completed_classes_of_the_group():
    async def test(session):
        summary = await service_for(session).summary(COACH_ID, "  TUESDAY   evening ")
        assert (summary.group_name, summary.class_count) == ("Tuesday evening", 2)
        assert summary.average_present == 7.0
        assert summary.checkin_share == 0.857  # 12 of 14
        assert summary.recent_class_count == 2
        reported = {(f.factor.value, f.name): f.class_count for f in summary.factors}
        assert reported[("discomfort", "Knee")] == 1
        assert reported[("poor_sleep", None)] >= 1
        assert [f.class_count for f in summary.factors] == sorted(reported.values(), reverse=True)

    rolled_back(test)


def test_classes_not_completed_or_without_check_ins():
    async def test(session):
        summary = await service_for(session).summary(COACH_ID, "Back care group")
        # S3 is closed, not completed; S6 has no check-ins: counted, but it says nothing about factors
        assert (summary.class_count, summary.checkin_share) == (1, 0.0)
        assert (summary.recent_class_count, summary.factors) == (0, [])

    rolled_back(test)


def test_another_coach_sees_nothing():
    async def test(session):
        service = service_for(session)
        assert (await service.summary(COACH_ID, "Former group")).class_count == 0
        assert (await service.list_sessions(COACH_ID, "Former group", PageParams())).total == 0

    rolled_back(test)


def test_sessions_latest_first_with_counts_and_accepted_changes():
    async def test(session):
        service = service_for(session)
        page = await service.list_sessions(COACH_ID, "tuesday evening", PageParams())
        assert ([s.id for s in page.items], page.total) == ([5, 1], 2)
        s5, s1 = page.items
        assert [(c.kind.value, c.new_exercise_name) for c in s5.accepted_changes] == [("advice", None)]
        assert next(d.count for d in s1.discomfort if d.code == "knee") == 4
        assert all(d.count > 0 for d in s1.discomfort)
        # the declined recommendations 2 and 4 are not listed
        assert sorted((c.kind.value, c.new_exercise_name) for c in s1.accepted_changes) == [
            ("alternative", "Supine Figure-Four Stretch – Static"),
            ("replacement", "Quadriceps Stretch – Standing – Static"),
        ]
        second = await service.list_sessions(COACH_ID, "Tuesday evening", PageParams(limit=1, offset=1))
        assert ([s.id for s in second.items], second.total) == ([1], 2)

    rolled_back(test)


def test_suggestions_list_a_group_once_as_written_last():
    async def test(session):
        sessions, _ = sessions_for(session)
        await sessions.create_session(
            COACH_ID, SessionCreate(plan_id=6, group_name="tuesday  Evening", starts_at=in_days(3))
        )
        names = await sessions.group_names(COACH_ID, None)
        assert [n for n in names if n.lower().startswith("tuesday")] == ["tuesday  Evening"]
        stored = await session.scalar(
            text("SELECT count(DISTINCT group_name) FROM kinetune.session WHERE group_name ILIKE 'tuesday%'")
        )
        assert stored == 2

    rolled_back(test)


def test_list_of_groups_most_recently_used_first():
    async def test(session):
        service = service_for(session)
        page = await service.list_groups(COACH_ID, PageParams())
        # S4 in 2 days, S3 in 45 min, S2 in 30 min, S5 a week ago; not "Former group" of coach 3
        assert [g.group_name for g in page.items] == [
            "Saturday open",
            "Back care group",
            "Lunch break group",
            "Tuesday evening",
        ]
        assert page.total == 4
        saturday, back, _, tuesday = page.items
        assert (saturday.class_count, saturday.last_class_at) == (0, None)
        assert saturday.next_session_at is not None
        assert back.class_count == 1 and back.last_class_at < back.next_session_at
        assert (tuesday.class_count, tuesday.next_session_at) == (2, None)

        await sessions_for(session)[0].create_session(
            COACH_ID, SessionCreate(plan_id=6, group_name="TUESDAY evening", starts_at=in_days(5))
        )
        first = await service.list_groups(COACH_ID, PageParams(limit=1))
        assert (first.items[0].group_name, first.items[0].class_count) == ("TUESDAY evening", 2)
        assert first.total == 4  # the same group, written differently

    rolled_back(test)
