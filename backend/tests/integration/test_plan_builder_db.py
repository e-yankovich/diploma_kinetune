"""The plan builder against a real PostgreSQL database, with its triggers.

Skipped unless TEST_DATABASE=1 (see test_plan_repository_db.py for the test
data). Every test runs in one outer transaction that is rolled back at the
end, so the test data never changes: the service's commit() only releases a
savepoint. Deferred constraints (unique positions) are checked at COMMIT,
which never comes here, so the tests check them with SET CONSTRAINTS ALL
IMMEDIATE after each operation.
"""

import asyncio
import os
import time

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_handlers import sqlstate
from app.core.errors import PlanLockedError, TargetDurationMissingError
from app.models.library import Exercise
from app.repositories.plan_repository import SqlAlchemyPlanRepository
from app.schemas.plan import PlanCreate, PlanItemCreate, PlanItemUpdate, PlanUpdate
from app.services.plan_service import PlanService
from tests.fakes import RULE_TEMPLATES

COACH_ID = 2

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def rolled_back(test):
    async def runner():
        from app.db.session import get_engine

        engine = get_engine()
        try:
            async with engine.connect() as connection:
                outer = await connection.begin()
                session = AsyncSession(
                    bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
                )
                try:
                    return await test(session)
                finally:
                    await session.close()
                    await outer.rollback()
        finally:
            # the pool belongs to this event loop: the next test runs in a new one
            await engine.dispose()

    return asyncio.run(runner())


async def positions_are_valid(session: AsyncSession) -> None:
    # raises on a duplicate (plan, phase, position) that would fail at COMMIT
    await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    await session.execute(text("SET CONSTRAINTS ALL DEFERRED"))


async def exercise_id(session: AsyncSession, name: str) -> int:
    return await session.scalar(select(Exercise.id).where(Exercise.name == name))


def test_build_a_plan_with_paired_sides_moves_and_deletes():
    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))
        neck = await exercise_id(session, "Neck Circles – Dynamic")
        half_split = await exercise_id(session, "Half Split Hamstring Stretch – Static")
        child = await exercise_id(session, "Child's Pose – Static")

        plan = await service.create_plan(COACH_ID, PlanCreate(title="Test flow", target_duration_min=10))
        assert (plan.status, plan.items, plan.is_locked) == ("draft", [], False)
        await service.add_item(
            COACH_ID, plan.id, PlanItemCreate(exercise_id=neck, phase="warm_up", reps_count=10), None
        )
        await service.add_item(
            COACH_ID, plan.id, PlanItemCreate(exercise_id=child, phase="main", reps_count=4), None
        )
        # one side of an asymmetric exercise: the other side right after it, in one operation
        plan = await service.add_item(
            COACH_ID,
            plan.id,
            PlanItemCreate(exercise_id=half_split, phase="main", position=1, side="left", reps_count=6),
            None,
        )
        await positions_are_valid(session)
        assert [(i.exercise.id, i.phase, i.position, i.side) for i in plan.items] == [
            (neck, "warm_up", 1, "both"),
            (half_split, "main", 1, "left"),
            (half_split, "main", 2, "right"),
            (child, "main", 3, "both"),
        ]
        # the durations come from the database formula (v_plan_item)
        assert plan.duration_sec == sum(i.duration_sec for i in plan.items)
        assert plan.items[1].duration_sec == 6 * plan.items[1].exercise.rep_duration_sec

        child_item = plan.items[3]
        plan = await service.update_item(
            COACH_ID, plan.id, child_item.id, PlanItemUpdate(phase="cool_down"), None
        )
        await positions_are_valid(session)
        assert [(i.phase, i.position) for i in plan.items] == [
            ("warm_up", 1),
            ("main", 1),
            ("main", 2),
            ("cool_down", 1),
        ]
        plan = await service.delete_item(COACH_ID, plan.id, plan.items[1].id, None)
        await positions_are_valid(session)
        assert [(i.side, i.position) for i in plan.items if i.phase == "main"] == [("right", 1)]

    rolled_back(test)


def test_side_both_to_left_adds_the_pair_and_a_change_makes_a_ready_plan_a_draft():
    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))
        ready = await service.get_plan(COACH_ID, 6)
        assert ready.status == "reviewed"
        # an unchanged value writes nothing: the ready plan stays ready
        same = await service.update_item(COACH_ID, 6, ready.items[0].id, PlanItemUpdate(reps_count=30), None)
        assert same.status == "reviewed"

        half_split = await exercise_id(session, "Half Split Hamstring Stretch – Static")
        plan = await service.add_item(
            COACH_ID, 6, PlanItemCreate(exercise_id=half_split, phase="main", reps_count=6), None
        )
        assert plan.status == "draft"  # trigger: any item change -> draft
        item = next(i for i in plan.items if i.exercise.id == half_split)
        assert item.duration_sec == 6 * item.exercise.rep_duration_sec  # alternating: the total
        plan = await service.update_item(COACH_ID, 6, item.id, PlanItemUpdate(side="left"), None)
        await positions_are_valid(session)
        pair = [i for i in plan.items if i.exercise.id == half_split]
        assert [(i.side, i.reps_count) for i in pair] == [("left", 3), ("right", 3)]
        assert pair[1].position == pair[0].position + 1

        plan = await service.update_plan(COACH_ID, 6, PlanUpdate(target_duration_min=None), None)
        assert plan.target_duration_min is None  # allowed again: the plan is a draft

    rolled_back(test)


def test_copy_of_a_locked_plan_is_an_editable_draft():
    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))
        source = await service.get_plan(COACH_ID, 1)
        copy = await service.copy_plan(COACH_ID, 1, None)
        assert (copy.title, copy.status, copy.is_locked) == ("Hips and hamstrings (copy)", "draft", False)
        assert [(i.exercise.id, i.phase, i.position, i.side) for i in copy.items] == [
            (i.exercise.id, i.phase, i.position, i.side) for i in source.items
        ]
        changed = await service.update_plan(COACH_ID, copy.id, PlanUpdate(title="Hips v2"), None)
        assert changed.title == "Hips v2"

    rolled_back(test)


def test_a_locked_plan_is_refused_by_the_service_and_by_the_trigger():
    async def test(session):
        repo = SqlAlchemyPlanRepository(session)
        with pytest.raises(PlanLockedError):
            await PlanService(repo).update_plan(COACH_ID, 1, PlanUpdate(title="x"), None)
        # without the service check the trigger refuses it (DQ31), and the error
        # handler finds the SQLSTATE and the trigger message on the driver error
        with pytest.raises(DBAPIError) as error:
            await repo.update_plan(1, {"title": "x"})
        assert sqlstate(error.value) == "P0001"
        assert "is locked" in error.value.orig.__cause__.message

    rolled_back(test)


def test_the_database_holds_the_same_rule_templates_as_the_tests():
    async def test(session):
        templates = await SqlAlchemyPlanRepository(session).rule_templates()
        assert templates == RULE_TEMPLATES

    rolled_back(test)


def test_check_of_the_test_plans():
    """Expected results of the test data (docs/database/test_data.md §2.2)."""

    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))

        async def warnings(plan_id):
            return {
                (w.rule_id, tuple(w.item_ids)): w.message
                for w in (await service.check_plan(COACH_ID, plan_id)).warnings
            }

        hips = await warnings(1)
        # Child's Pose follows both quadriceps stretches 6-7 items later: since migration 0007
        # the distance no longer matters (BR6)
        assert hips == {}
        back_care = await warnings(2)
        # compensation missing for Supine Spinal Twist – Static (item 214): none of its options follows
        assert "none follows" in back_care[(6, (214,))]
        assert '"Knees to Chest – Static"' in back_care[(6, (214,))]
        splits = await warnings(5)
        assert splits[(8, ())] == "The plan lasts 13 min; the target is 45 min (allowed difference: 5 min)."
        assert (5, (503, 504, 506)) in splits  # 2 of 3, the left/right pair is one static exercise
        shoulders = await warnings(4)
        assert shoulders[(1, ())].endswith("the cool-down is missing.")
        ankles = await warnings(6)
        assert ankles == {}  # Constructive Rest – Static is a relaxation exercise: BR4 is not checked

    rolled_back(test)


def test_finish_steps_through_the_statuses_allowed_by_the_trigger():
    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))
        copy = await service.copy_plan(COACH_ID, 2, None)  # a draft with a BR6 warning
        result = await service.finish_plan(COACH_ID, copy.id, False, None)
        assert result.plan.status == "completed" and result.warnings
        result = await service.finish_plan(COACH_ID, copy.id, True, None)
        assert result.plan.status == "reviewed"  # "Finish anyway"
        draft = await service.create_plan(COACH_ID, PlanCreate(title="No target"))
        with pytest.raises(TargetDurationMissingError):
            await service.finish_plan(COACH_ID, draft.id, True, None)

    rolled_back(test)


def test_nfr2_check_of_twenty_exercises_within_one_second():
    async def test(session):
        service = PlanService(SqlAlchemyPlanRepository(session))
        copy = await service.copy_plan(COACH_ID, 1, None)  # 18 items
        neck = await exercise_id(session, "Neck Circles – Dynamic")
        for _ in range(2):
            await service.add_item(
                COACH_ID, copy.id, PlanItemCreate(exercise_id=neck, phase="main", reps_count=10), None
            )
        assert (await service.get_plan(COACH_ID, copy.id)).item_count == 20
        start = time.perf_counter()
        await service.check_plan(COACH_ID, copy.id)
        assert time.perf_counter() - start < 1.0

    rolled_back(test)
