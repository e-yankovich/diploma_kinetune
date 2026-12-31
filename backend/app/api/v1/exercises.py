"""Exercise library endpoints (US1.2). Read-only; the library is loaded by the import script.

Coach only (decided 10 Dec 2026, closed with the login in plan step 6): every
operation depends on the current coach, also when it does not use it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.auth import get_current_coach
from app.api.deps import ExerciseServiceDep
from app.api.pagination import PageParamsDep
from app.repositories.exercise_repository import ExerciseFilter
from app.schemas.errors import COACH_ONLY, NOT_FOUND, UNAVAILABLE, VALIDATION
from app.schemas.exercise import (
    BodyAreaOut,
    ExerciseDetail,
    ExerciseMode,
    ExerciseSort,
    ExerciseSummary,
    FamilyOut,
    StartingPose,
)
from app.schemas.pagination import Page

router = APIRouter(
    tags=["Exercise library"],
    responses={**COACH_ONLY, **VALIDATION, **UNAVAILABLE},
    dependencies=[Depends(get_current_coach)],
)


@router.get(
    "/exercises",
    response_model=Page[ExerciseSummary],
    summary="List exercises (paginated)",
    description="All filters are combined with AND. `total` is the number of exercises that "
    "match the filters on all pages.",
)
async def list_exercises(
    service: ExerciseServiceDep,
    page: PageParamsDep,
    q: Annotated[str | None, Query(min_length=2, max_length=100, description="Part of the name")] = None,
    mode: ExerciseMode | None = None,
    starting_pose: StartingPose | None = None,
    difficulty: Annotated[int | None, Query(ge=1, le=3)] = None,
    family_id: Annotated[int | None, Query(gt=0)] = None,
    body_area_id: Annotated[
        int | None,
        Query(gt=0, description="Exercises that load any joint of this body area (main or secondary)"),
    ] = None,
    include_inactive: bool = False,
    sort: ExerciseSort = ExerciseSort.NAME,
) -> Page[ExerciseSummary]:
    flt = ExerciseFilter(
        q=q,
        mode=mode,
        starting_pose=starting_pose,
        difficulty=difficulty,
        family_id=family_id,
        body_area_id=body_area_id,
        active_only=not include_inactive,
        sort=sort,
    )
    return await service.list_exercises(flt, page)


@router.get(
    "/exercises/{exercise_id}",
    response_model=ExerciseDetail,
    summary="Get one exercise",
    description="With its joints and their load, muscles, compensating exercises and both graphs: "
    "`variations` (same family, each with a `level`), `regressions` (one step easier) and "
    "`progressions` (one step harder). Inactive exercises are returned too.",
    responses=NOT_FOUND,
)
async def get_exercise(
    service: ExerciseServiceDep, exercise_id: Annotated[int, Path(gt=0)]
) -> ExerciseDetail:
    return await service.get_exercise(exercise_id)


@router.get(
    "/families",
    response_model=list[FamilyOut],
    summary="List exercise families",
    description="Every family with the number of its active exercises and the first three names. Use "
    "the `id` as `family_id` in the list of exercises. Not paginated: about 20 rows.",
)
async def list_families(service: ExerciseServiceDep) -> list[FamilyOut]:
    # not paginated on purpose: about 20 rows of reference data (docs/api/strategy.md)
    return await service.list_families()


@router.get(
    "/body-areas",
    response_model=list[BodyAreaOut],
    summary="List body areas",
    description="Reference data for the body-area filter of the library, ordered from head to foot.",
)
async def list_body_areas(service: ExerciseServiceDep) -> list[BodyAreaOut]:
    return await service.list_body_areas()
