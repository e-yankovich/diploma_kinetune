"""Training plan endpoints (US2.1, US2.2). Coach only: every operation needs the current coach."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.auth import CurrentCoach
from app.api.deps import PlanServiceDep
from app.api.pagination import PageParamsDep
from app.repositories.plan_repository import PlanFilter
from app.schemas.errors import NOT_FOUND, UNAUTHORIZED, UNAVAILABLE, VALIDATION
from app.schemas.pagination import Page
from app.schemas.plan import PlanDetail, PlanDisplayStatus, PlanSort, PlanSummary

router = APIRouter(tags=["Plans"], responses={**UNAUTHORIZED, **VALIDATION, **UNAVAILABLE})


@router.get(
    "/plans",
    response_model=Page[PlanSummary],
    summary="List the coach's plans (paginated)",
    description="Only the plans of the current coach. `display_status`: draft (also a completed plan "
    "with unconfirmed warnings), ready (reviewed, not locked) or locked. Default sort "
    "`recently_used`: the plan used last first, never-used plans after them by last edit.",
)
async def list_plans(
    coach: CurrentCoach,
    service: PlanServiceDep,
    page: PageParamsDep,
    q: Annotated[str | None, Query(min_length=2, max_length=100, description="Part of the title")] = None,
    display_status: Annotated[
        PlanDisplayStatus | None, Query(description="Only plans with this display status; empty = all")
    ] = None,
    sort: PlanSort = PlanSort.RECENTLY_USED,
) -> Page[PlanSummary]:
    flt = PlanFilter(q=q, display_status=display_status, sort=sort)
    return await service.list_plans(coach.id, flt, page)


@router.get(
    "/plans/{plan_id}",
    response_model=PlanDetail,
    summary="Get one plan with its items",
    description="Items in class order with the calculated duration. A plan of another coach "
    "answers 404, like a plan that does not exist.",
    responses=NOT_FOUND,
)
async def get_plan(
    coach: CurrentCoach, service: PlanServiceDep, plan_id: Annotated[int, Path(gt=0)]
) -> PlanDetail:
    return await service.get_plan(coach.id, plan_id)
