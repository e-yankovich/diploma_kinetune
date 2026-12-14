"""Repository tests against a real PostgreSQL database with the imported library.

Skipped unless TEST_DATABASE=1 and the DB_* variables point to a database
migrated to 0004 with the library imported (see docs/testing.md).
"""

import asyncio
import os

import pytest

from app.repositories.exercise_repository import ExerciseFilter, SqlAlchemyExerciseRepository
from app.schemas.exercise import ExerciseMode, ExerciseSort
from app.schemas.pagination import PageParams

ALL = PageParams(limit=100)  # the whole library (about 100 exercises) on one page

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def with_repository(test):
    async def runner():
        from app.db.session import get_engine, get_session_factory

        async with get_session_factory()() as session:
            result = await test(SqlAlchemyExerciseRepository(session))
        await get_engine().dispose()
        return result

    return asyncio.run(runner())


def test_filters_and_sorting():
    async def test(repo):
        static_hard, total = await repo.list_exercises(
            ExerciseFilter(mode=ExerciseMode.STATIC, difficulty=3), ALL
        )
        assert static_hard and all(e.mode == "static" and e.difficulty == 3 for e in static_hard)
        assert total == len(static_hard)
        by_difficulty, _ = await repo.list_exercises(ExerciseFilter(sort=ExerciseSort.DIFFICULTY), ALL)
        assert [e.difficulty for e in by_difficulty] == sorted(e.difficulty for e in by_difficulty)
        found, _ = await repo.list_exercises(ExerciseFilter(q="ankle circles"), ALL)
        assert {e.name for e in found} >= {"Ankle Circles – Standing", "Ankle Circles – Seated"}

    with_repository(test)


def test_pages_cover_the_library_once_in_a_stable_order():
    async def test(repo):
        everything, total = await repo.list_exercises(ExerciseFilter(), ALL)
        assert total == len(everything) > 40
        pages = []
        for offset in range(0, total, 20):
            page, page_total = await repo.list_exercises(ExerciseFilter(), PageParams(20, offset))
            assert page_total == total
            pages.extend(e.id for e in page)
        assert pages == [e.id for e in everything]  # no gaps, no duplicates
        beyond, beyond_total = await repo.list_exercises(ExerciseFilter(), PageParams(20, total))
        assert (beyond, beyond_total) == ([], total)

    with_repository(test)


def test_body_area_filter_uses_main_and_secondary_joints():
    async def test(repo):
        areas = {a.code: a for a in await repo.list_body_areas()}
        assert len(areas) == 10
        assert areas["abdomen"].joint_count == 0 and areas["ankle_foot"].joint_count == 2
        # US1.2 AC1: "joint: knee" and "type: static" -> only exercises matching both
        knee_static, total = await repo.list_exercises(
            ExerciseFilter(body_area_id=areas["knee"].id, mode=ExerciseMode.STATIC), ALL
        )
        assert knee_static and total == len(knee_static)
        for ex in knee_static:
            detail = await repo.get_exercise(ex.id)
            assert ex.mode == "static" and "knee" in {j.joint.name for j in detail.joints}
        none, total = await repo.list_exercises(ExerciseFilter(body_area_id=areas["abdomen"].id), ALL)
        assert (none, total) == ([], 0)

    with_repository(test)


def test_family_counts_and_first_exercises():
    async def test(repo):
        families = await repo.list_families()
        ankle = next(f for f in families if f.name == "ankle mobility")
        members, total = await repo.list_exercises(ExerciseFilter(family_id=ankle.id), ALL)
        assert total == ankle.exercise_count == len(members)  # active members, like the list
        assert list(ankle.first_exercises) == [e.name for e in members][:3]  # same database order
        assert all(len(f.first_exercises) == min(3, f.exercise_count) for f in families)

    with_repository(test)


def test_graphs_of_ankle_circles_standing():
    async def test(repo):
        [standing], _ = await repo.list_exercises(ExerciseFilter(q="Ankle Circles – Standing"), ALL)
        detail = await repo.get_exercise(standing.id)
        assert {j.joint.name for j in detail.joints} == {"ankle"}
        variations = {e.name for e in await repo.list_variations(standing.id)}
        regressions = {e.name for e in await repo.list_regressions(standing.id)}
        assert "Ankle Circles – Seated" in variations & regressions  # in both graphs
        assert standing.name not in variations
        assert await repo.get_exercise(10**6) is None

    with_repository(test)
