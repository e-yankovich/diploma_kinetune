"""Plan and account repository tests against a real PostgreSQL database.

Skipped unless TEST_DATABASE=1 and the DB_* variables point to a database
with the library and the test data (db/seed/test_data.sql; see docs/testing.md).
Test data: coach 2 has plans 1-7; plans 1, 2, 3 are locked (a session with
the check-in closed), plan 6 is ready, plans 4, 5, 7 are drafts (5 is
completed); plan 8 belongs to coach 3 (deactivated); account 1 is the admin.
"""

import asyncio
import os

import pytest

from app.repositories.account_repository import SqlAlchemyAccountRepository
from app.repositories.plan_repository import PlanFilter, SqlAlchemyPlanRepository
from app.schemas.pagination import PageParams
from app.schemas.plan import PlanDisplayStatus, PlanSort

COACH_ID = 2
ALL = PageParams(limit=100)

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def with_session(test):
    async def runner():
        from app.db.session import get_engine, get_session_factory

        async with get_session_factory()() as session:
            result = await test(session)
        await get_engine().dispose()
        return result

    return asyncio.run(runner())


async def ids(repo, **filter_values) -> list[int]:
    rows, total = await repo.list_plans(COACH_ID, PlanFilter(**filter_values), ALL)
    assert total == len(rows)
    return [r.id for r in rows]


def test_only_the_coach_plans_with_display_status_filters():
    async def test(session):
        repo = SqlAlchemyPlanRepository(session)
        everything = await ids(repo)
        assert set(everything) >= {1, 2, 3, 4, 5, 6, 7} and 8 not in everything
        locked = set(await ids(repo, display_status=PlanDisplayStatus.LOCKED))
        ready = set(await ids(repo, display_status=PlanDisplayStatus.READY))
        draft = set(await ids(repo, display_status=PlanDisplayStatus.DRAFT))
        assert {1, 2, 3} <= locked and 6 in ready and {4, 5, 7} <= draft
        assert locked | ready | draft == set(everything)  # every plan in exactly one group
        assert not (locked & ready or locked & draft or ready & draft)
        # case-insensitive; plan 7 is the copy "Hips and hamstrings (copy)"
        assert set(await ids(repo, q="HAMSTRING")) == {1, 7}
        # the plan picker of a new session: ready and locked plans, never a draft
        assert set(await ids(repo, schedulable=True)) == locked | ready

    with_session(test)


def test_calculated_columns():
    async def test(session):
        repo = SqlAlchemyPlanRepository(session)
        rows = {r.id: r for r in (await repo.list_plans(COACH_ID, PlanFilter(), ALL))[0]}
        # plan 1: S1 done 14 days ago, S2 reviewed in 30 minutes (future: not "last used")
        assert rows[1].used_count == 2 and rows[1].is_locked
        # plan 3: S5 done 7 days ago; S4 is still open (does not count)
        assert rows[3].used_count == 1
        assert rows[2].last_used_at > rows[3].last_used_at > rows[1].last_used_at
        assert rows[6].used_count == 0 and rows[6].last_used_at is None and not rows[6].is_locked
        # reviewed test plans got the calculated duration as their target (BR8 holds)
        assert round(rows[6].duration_sec / 60) == rows[6].target_duration_min
        assert rows[4].target_duration_min is None and rows[4].item_count == 2

    with_session(test)


def test_sorting():
    async def test(session):
        repo = SqlAlchemyPlanRepository(session)
        recent = await ids(repo)
        assert recent[:3] == [2, 3, 1]  # used 3, 7 and 14 days ago; never-used plans after them
        rows = (await repo.list_plans(COACH_ID, PlanFilter(sort=PlanSort.DURATION), ALL))[0]
        assert [r.duration_sec for r in rows] == sorted(r.duration_sec for r in rows)
        rows = (await repo.list_plans(COACH_ID, PlanFilter(sort=PlanSort.TITLE), ALL))[0]
        assert [r.title.lower() for r in rows] == sorted(r.title.lower() for r in rows)
        rows = (await repo.list_plans(COACH_ID, PlanFilter(sort=PlanSort.LAST_EDITED), ALL))[0]
        assert [r.updated_at for r in rows] == sorted((r.updated_at for r in rows), reverse=True)
        first, total = await repo.list_plans(COACH_ID, PlanFilter(), PageParams(limit=2, offset=1))
        assert [r.id for r in first] == recent[1:3] and total == len(recent)

    with_session(test)


def test_plan_with_items_in_class_order():
    async def test(session):
        repo = SqlAlchemyPlanRepository(session)
        plan = await repo.get_plan(COACH_ID, 1)
        items = await repo.list_items(1)
        assert plan.item_count == len(items) == 18
        assert plan.duration_sec == sum(i.duration_sec for i in items)
        assert [i.phase for i in items[:6]] == ["warm_up"] * 5 + ["main"]
        assert items[-1].phase == "cool_down"
        pair = [i for i in items if i.id in (107, 108)]
        assert [(i.side, i.exercise.name) for i in pair] == [
            ("left", "Half Split Hamstring Stretch – Static"),
            ("right", "Half Split Hamstring Stretch – Static"),
        ]
        # Ankle Circles – Standing (asymmetric) with alternating sides: the total of both sides
        ankle = next(i for i in items if i.id == 103)
        assert ankle.duration_sec == ankle.reps_count * ankle.exercise.rep_duration_sec
        assert await repo.get_plan(COACH_ID, 8) is None  # plan of coach 3
        assert await repo.get_plan(COACH_ID, 10**6) is None

    with_session(test)


def test_current_coach_is_an_active_account_with_the_coach_role():
    async def test(session):
        accounts = SqlAlchemyAccountRepository(session)
        coach = await accounts.get_active_coach(2)
        assert coach is not None and coach.display_name == "Laura (demo coach)"
        assert await accounts.get_active_coach(3) is None  # deactivated coach
        assert await accounts.get_active_coach(1) is None  # admin, not a coach
        assert await accounts.get_active_coach(10**6) is None

    with_session(test)
