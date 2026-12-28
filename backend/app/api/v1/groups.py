"""Group history endpoints (US6.2). Coach only.

A group is the free text label of the coach's sessions, so it has no id: the name
is a query parameter. Only completed classes and only counts of the group.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints

from app.api.auth import CurrentCoach
from app.api.deps import GroupServiceDep
from app.api.pagination import PageParamsDep
from app.schemas.errors import COACH_ONLY, UNAVAILABLE, VALIDATION
from app.schemas.group import GroupListItem, GroupSession, GroupSummary
from app.schemas.pagination import Page
from app.schemas.session import GROUP_MAX

router = APIRouter(tags=["Groups"], responses={**COACH_ONLY, **VALIDATION, **UNAVAILABLE})


def group_name_param(
    group_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=GROUP_MAX),
        Query(description="Name of the group; letter case and repeated spaces do not matter"),
    ],
) -> str:
    return group_name


GroupNameDep = Annotated[str, Depends(group_name_param)]


@router.get(
    "/groups",
    response_model=Page[GroupListItem],
    summary="List the coach's groups (paginated)",
    description="Every group name used in a session, the most recently used first, with the number of "
    "completed classes, the latest completed class and the next planned session.",
)
async def list_groups(
    coach: CurrentCoach, service: GroupServiceDep, page: PageParamsDep
) -> Page[GroupListItem]:
    return await service.list_groups(coach.id, page)


@router.get(
    "/groups/summary",
    response_model=GroupSummary,
    summary="Summary of a group",
    description="Completed classes of the group: how many, participants per class, share of check-ins, "
    "and in how many of the latest 10 classes with check-ins each factor was reported. Counts only, "
    "never a single answer. A name without completed classes answers `class_count` 0.",
)
async def group_summary(
    coach: CurrentCoach, service: GroupServiceDep, group_name: GroupNameDep
) -> GroupSummary:
    return await service.summary(coach.id, group_name)


@router.get(
    "/groups/sessions",
    response_model=Page[GroupSession],
    summary="Completed classes of a group (paginated)",
    description="Latest first: the plan, participants, check-ins, reported factors as counts and the "
    "accepted recommendations.",
)
async def group_sessions(
    coach: CurrentCoach, service: GroupServiceDep, group_name: GroupNameDep, page: PageParamsDep
) -> Page[GroupSession]:
    return await service.list_sessions(coach.id, group_name, page)
