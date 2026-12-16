"""Training plan endpoints (US2.1, US2.2). Coach only: every operation needs the current coach.

The builder saves automatically with one short request per action (add,
change, move or delete an item; change a plan field). Every write answers
with the whole plan and its new version (body `version` and the ETag
header); a client that sends the version back in If-Match gets 412 when the
plan was changed meanwhile, e.g. in another tab.
"""

from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, Response, status

from app.api.auth import CurrentCoach
from app.api.deps import PlanServiceDep
from app.api.pagination import PageParamsDep
from app.repositories.plan_repository import PlanFilter
from app.schemas.errors import (
    CONFLICT,
    NOT_FOUND,
    PRECONDITION_FAILED,
    UNAUTHORIZED,
    UNAVAILABLE,
    VALIDATION,
)
from app.schemas.pagination import Page
from app.schemas.plan import (
    PlanCheck,
    PlanCopyCreate,
    PlanCreate,
    PlanDetail,
    PlanDisplayStatus,
    PlanFinish,
    PlanFinishResult,
    PlanItemCreate,
    PlanItemUpdate,
    PlanSort,
    PlanSummary,
    PlanUpdate,
)

router = APIRouter(tags=["Plans"], responses={**UNAUTHORIZED, **VALIDATION, **UNAVAILABLE})

PlanId = Annotated[int, Path(gt=0)]
ItemId = Annotated[int, Path(gt=0)]
IfMatch = Annotated[
    str | None,
    Header(
        description="The plan `version` (ETag) the change is based on; with another version "
        "the request fails with 412. Empty = no check"
    ),
]
WRITE_RESPONSES = {**NOT_FOUND, **CONFLICT, **PRECONDITION_FAILED}


def _version(if_match: str | None) -> str | None:
    # an ETag may come quoted and marked weak (W/"..."); the value is what counts
    return if_match.removeprefix("W/").strip('"') if if_match else None


def _with_etag(response: Response, plan: PlanDetail) -> PlanDetail:
    response.headers["ETag"] = f'"{plan.version}"'
    return plan


@router.get(
    "/plans",
    response_model=Page[PlanSummary],
    summary="List the coach's plans (paginated)",
    description="Only the plans of the current coach. `display_status`: draft (also a completed plan "
    "with unconfirmed warnings), ready (reviewed, not locked) or locked. Default sort "
    "`recently_used`: the plan used last first, never-used plans after them by last edit. "
    "`schedulable=true`: only plans a session can use (ready or locked), for the plan picker.",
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
    schedulable: Annotated[
        bool, Query(description="Only plans a session can use: ready or locked (status reviewed)")
    ] = False,
) -> Page[PlanSummary]:
    flt = PlanFilter(q=q, display_status=display_status, sort=sort, schedulable=schedulable)
    return await service.list_plans(coach.id, flt, page)


@router.post(
    "/plans",
    response_model=PlanDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a plan",
    description="A new empty plan with status draft. The target duration may stay empty while "
    "the plan is a draft.",
)
async def create_plan(
    coach: CurrentCoach, service: PlanServiceDep, data: PlanCreate, response: Response
) -> PlanDetail:
    plan = await service.create_plan(coach.id, data)
    response.headers["Location"] = f"/api/v1/plans/{plan.id}"
    return _with_etag(response, plan)


@router.get(
    "/plans/{plan_id}",
    response_model=PlanDetail,
    summary="Get one plan with its items",
    description="Items in class order with the calculated duration. A plan of another coach "
    "answers 404, like a plan that does not exist.",
    responses=NOT_FOUND,
)
async def get_plan(
    coach: CurrentCoach, service: PlanServiceDep, plan_id: PlanId, response: Response
) -> PlanDetail:
    return _with_etag(response, await service.get_plan(coach.id, plan_id))


@router.patch(
    "/plans/{plan_id}",
    response_model=PlanDetail,
    summary="Change the title, notes or target duration",
    description="Only the fields sent change; `null` clears notes or the target duration. "
    "A real change moves a finished plan back to draft. A locked plan answers 409.",
    responses=WRITE_RESPONSES,
)
async def update_plan(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    data: PlanUpdate,
    response: Response,
    if_match: IfMatch = None,
) -> PlanDetail:
    plan = await service.update_plan(coach.id, plan_id, data, _version(if_match))
    return _with_etag(response, plan)


@router.post(
    "/plans/{plan_id}/items",
    response_model=PlanDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Add an exercise to a phase",
    description="Inserts the exercise at `position` (default: end of the phase); the items after it "
    "move down. `side` left or right (asymmetric exercises only) also adds the other side right "
    "after it with the same reps. Only active exercises can be added. Answers with the whole plan.",
    responses=WRITE_RESPONSES,
)
async def add_item(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    data: PlanItemCreate,
    response: Response,
    if_match: IfMatch = None,
) -> PlanDetail:
    plan = await service.add_item(coach.id, plan_id, data, _version(if_match))
    return _with_etag(response, plan)


@router.patch(
    "/plans/{plan_id}/items/{item_id}",
    response_model=PlanDetail,
    summary="Change reps or side, or move an item",
    description="`reps_count` changes the duration of the item. `side` both → left adds the right "
    "side right after it (and the other way round); other side changes touch no other item. "
    "`phase` and/or `position` move the item (empty position = end of the phase). "
    "Answers with the whole plan.",
    responses=WRITE_RESPONSES,
)
async def update_item(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    item_id: ItemId,
    data: PlanItemUpdate,
    response: Response,
    if_match: IfMatch = None,
) -> PlanDetail:
    plan = await service.update_item(coach.id, plan_id, item_id, data, _version(if_match))
    return _with_etag(response, plan)


@router.delete(
    "/plans/{plan_id}/items/{item_id}",
    response_model=PlanDetail,
    summary="Remove an item",
    description="The items after it move up. The other item of a left/right pair stays. "
    "Answers with the whole plan.",
    responses=WRITE_RESPONSES,
)
async def delete_item(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    item_id: ItemId,
    response: Response,
    if_match: IfMatch = None,
) -> PlanDetail:
    plan = await service.delete_item(coach.id, plan_id, item_id, _version(if_match))
    return _with_etag(response, plan)


@router.post(
    "/plans/{plan_id}/copies",
    response_model=PlanDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Copy a plan",
    description="A new draft with the same fields and items, not locked. Any plan can be copied; "
    "this is how a locked plan gets a new version.",
    responses=NOT_FOUND,
)
async def copy_plan(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    response: Response,
    data: PlanCopyCreate | None = None,
) -> PlanDetail:
    plan = await service.copy_plan(coach.id, plan_id, data.title if data else None)
    response.headers["Location"] = f"/api/v1/plans/{plan.id}"
    return _with_etag(response, plan)


@router.get(
    "/plans/{plan_id}/check",
    response_model=PlanCheck,
    summary="Check the plan against the training rules (BR1–BR8)",
    description="Read only: the plan does not change. Every warning names the problem in words "
    "and the items it is about; an empty list means no issues found. The builder calls it after "
    "every change. Also works on a locked plan.",
    responses=NOT_FOUND,
)
async def check_plan(coach: CurrentCoach, service: PlanServiceDep, plan_id: PlanId) -> PlanCheck:
    return await service.check_plan(coach.id, plan_id)


@router.post(
    "/plans/{plan_id}/finish",
    response_model=PlanFinishResult,
    summary="Finish the plan",
    description="Runs the check. No warnings: the plan becomes ready (status reviewed). Warnings: "
    "the plan becomes completed (shown as draft) and the answer lists them; the same request with "
    '`confirm_warnings: true` ("Finish anyway") makes it ready. Needs a target duration (409 '
    "`target_duration_missing` otherwise). Send If-Match with the version the coach saw the "
    "warnings for.",
    responses=WRITE_RESPONSES,
)
async def finish_plan(
    coach: CurrentCoach,
    service: PlanServiceDep,
    plan_id: PlanId,
    response: Response,
    data: PlanFinish | None = None,
    if_match: IfMatch = None,
) -> PlanFinishResult:
    result = await service.finish_plan(
        coach.id, plan_id, bool(data and data.confirm_warnings), _version(if_match)
    )
    response.headers["ETag"] = f'"{result.plan.version}"'
    return result
