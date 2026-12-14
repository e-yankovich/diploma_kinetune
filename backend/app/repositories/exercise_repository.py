"""Data access for the exercise library.

The service depends on the ExerciseRepository protocol (dependency inversion);
SqlAlchemyExerciseRepository is the PostgreSQL implementation, and the unit
tests use an in-memory fake.
"""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.library import (
    BodyArea,
    Exercise,
    ExerciseFamily,
    ExerciseJoint,
    ExerciseMuscle,
    ExerciseRelation,
    Joint,
    exercise_family_member,
)
from app.schemas.exercise import ExerciseMode, ExerciseSort, StartingPose
from app.schemas.pagination import PageParams

FIRST_EXERCISES_PER_FAMILY = 3  # names shown on a family card


@dataclass(frozen=True)
class ExerciseFilter:
    q: str | None = None
    mode: ExerciseMode | None = None
    starting_pose: StartingPose | None = None
    difficulty: int | None = None
    family_id: int | None = None
    body_area_id: int | None = None
    active_only: bool = True
    sort: ExerciseSort = ExerciseSort.NAME


@dataclass(frozen=True)
class FamilyCount:
    id: int
    name: str
    exercise_count: int
    first_exercises: tuple[str, ...] = ()


@dataclass(frozen=True)
class BodyAreaRow:
    id: int
    code: str
    name: str
    joint_count: int


class ExerciseRepository(Protocol):
    async def list_exercises(self, flt: ExerciseFilter, page: PageParams) -> tuple[list[Exercise], int]: ...
    async def get_exercise(self, exercise_id: int) -> Exercise | None: ...
    async def list_variations(self, exercise_id: int) -> list[Exercise]: ...
    async def list_regressions(self, exercise_id: int) -> list[Exercise]: ...
    async def list_progressions(self, exercise_id: int) -> list[Exercise]: ...
    async def list_families(self) -> list[FamilyCount]: ...
    async def list_body_areas(self) -> list[BodyAreaRow]: ...


def _apply_filter(stmt: Select, flt: ExerciseFilter) -> Select:
    """WHERE clauses of the library filter (every value is a bound parameter: no SQL injection)."""
    if flt.q:
        stmt = stmt.where(Exercise.name.ilike(f"%{flt.q}%"))
    if flt.mode:
        stmt = stmt.where(Exercise.mode == flt.mode.value)
    if flt.starting_pose:
        stmt = stmt.where(Exercise.starting_pose == flt.starting_pose.value)
    if flt.difficulty:
        stmt = stmt.where(Exercise.difficulty == flt.difficulty)
    if flt.family_id:
        stmt = stmt.where(
            Exercise.id.in_(
                select(exercise_family_member.c.exercise_id).where(
                    exercise_family_member.c.family_id == flt.family_id
                )
            )
        )
    if flt.body_area_id:
        # any joint of the body area, main or secondary, at any load level
        stmt = stmt.where(
            Exercise.id.in_(
                select(ExerciseJoint.exercise_id)
                .join(Joint, Joint.id == ExerciseJoint.joint_id)
                .where(Joint.body_area_id == flt.body_area_id)
            )
        )
    if flt.active_only:
        stmt = stmt.where(Exercise.is_active)
    return stmt


class SqlAlchemyExerciseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_exercises(self, flt: ExerciseFilter, page: PageParams) -> tuple[list[Exercise], int]:
        """One page of the filtered library and the number of all matching exercises."""
        total = await self._session.scalar(_apply_filter(select(func.count(Exercise.id)), flt))
        order = (
            (Exercise.difficulty, Exercise.name) if flt.sort == ExerciseSort.DIFFICULTY else (Exercise.name,)
        )
        stmt = (
            _apply_filter(select(Exercise).options(selectinload(Exercise.families)), flt)
            .order_by(*order, Exercise.id)  # id last: a stable order, so pages never overlap
            .limit(page.limit)
            .offset(page.offset)
        )
        result = await self._session.scalars(stmt)
        return list(result), total or 0

    async def get_exercise(self, exercise_id: int) -> Exercise | None:
        stmt = (
            select(Exercise)
            .where(Exercise.id == exercise_id)
            .options(
                selectinload(Exercise.families),
                selectinload(Exercise.joints).joinedload(ExerciseJoint.joint),
                selectinload(Exercise.muscles).joinedload(ExerciseMuscle.muscle),
                selectinload(Exercise.compensations),
            )
        )
        return await self._session.scalar(stmt)

    async def list_variations(self, exercise_id: int) -> list[Exercise]:
        """Members of the exercise's families (one hop through the family; star storage)."""
        own = exercise_family_member.alias("own")
        other = exercise_family_member.alias("other")
        stmt = (
            select(Exercise)
            .join(other, other.c.exercise_id == Exercise.id)
            .join(own, own.c.family_id == other.c.family_id)
            .where(own.c.exercise_id == exercise_id, Exercise.id != exercise_id)
            .distinct()
            .order_by(Exercise.name)
        )
        return list(await self._session.scalars(stmt))

    async def list_regressions(self, exercise_id: int) -> list[Exercise]:
        """One step easier: progression edges followed backwards."""
        stmt = (
            select(Exercise)
            .join(ExerciseRelation, ExerciseRelation.from_exercise_id == Exercise.id)
            .where(ExerciseRelation.to_exercise_id == exercise_id)
            .order_by(Exercise.name)
        )
        return list(await self._session.scalars(stmt))

    async def list_progressions(self, exercise_id: int) -> list[Exercise]:
        """One step harder: progression edges followed forwards."""
        stmt = (
            select(Exercise)
            .join(ExerciseRelation, ExerciseRelation.to_exercise_id == Exercise.id)
            .where(ExerciseRelation.from_exercise_id == exercise_id)
            .order_by(Exercise.name)
        )
        return list(await self._session.scalars(stmt))

    async def list_families(self) -> list[FamilyCount]:
        """Families with the number of their active exercises and the first names (alphabetical).

        Only active exercises count, the same ones the library list shows by default,
        so a family card and the list it opens agree.
        """
        members = (
            select(
                exercise_family_member.c.family_id,
                Exercise.name,
                func.row_number()
                .over(partition_by=exercise_family_member.c.family_id, order_by=Exercise.name)
                .label("position"),
            )
            .join(Exercise, Exercise.id == exercise_family_member.c.exercise_id)
            .where(Exercise.is_active)
            .subquery()
        )
        counts = await self._session.execute(
            select(ExerciseFamily.id, ExerciseFamily.name, func.count(members.c.name))
            .join(members, members.c.family_id == ExerciseFamily.id, isouter=True)
            .group_by(ExerciseFamily.id, ExerciseFamily.name)
            .order_by(ExerciseFamily.name)
        )
        first = await self._session.execute(
            select(members.c.family_id, members.c.name)
            .where(members.c.position <= FIRST_EXERCISES_PER_FAMILY)
            .order_by(members.c.family_id, members.c.position)
        )
        names: dict[int, list[str]] = {}
        for family_id, name in first:
            names.setdefault(family_id, []).append(name)
        return [
            FamilyCount(id=r[0], name=r[1], exercise_count=r[2], first_exercises=tuple(names.get(r[0], [])))
            for r in counts
        ]

    async def list_body_areas(self) -> list[BodyAreaRow]:
        """Body areas with the number of their joints (some areas, e.g. abdomen, have none)."""
        stmt = (
            select(BodyArea.id, BodyArea.code, BodyArea.name_en, func.count(Joint.id))
            .join(Joint, Joint.body_area_id == BodyArea.id, isouter=True)
            .group_by(BodyArea.id, BodyArea.code, BodyArea.name_en)
            .order_by(BodyArea.id)
        )
        rows = await self._session.execute(stmt)
        return [BodyAreaRow(id=r[0], code=r[1], name=r[2], joint_count=r[3]) for r in rows]
