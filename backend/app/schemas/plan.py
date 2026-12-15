"""API data models (Pydantic) of training plans (US2.1, US2.2)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.exercise import ExerciseMode


class PlanStatus(StrEnum):
    """Status stored in the database."""

    DRAFT = "draft"  # being built or edited
    COMPLETED = "completed"  # "Finish plan" pressed, warnings not confirmed yet
    REVIEWED = "reviewed"  # no warnings, or "Finish anyway"


class PlanDisplayStatus(StrEnum):
    """Status shown to the coach: draft and completed are both Draft; locked is calculated."""

    DRAFT = "draft"
    READY = "ready"
    LOCKED = "locked"


class PlanSort(StrEnum):
    RECENTLY_USED = "recently_used"  # last used first, then never-used plans by last edit
    LAST_EDITED = "last_edited"
    TITLE = "title"
    DURATION = "duration"  # calculated duration, shortest first


class Phase(StrEnum):
    WARM_UP = "warm_up"
    MAIN = "main"
    COOL_DOWN = "cool_down"


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    BOTH = "both"


def display_status(status: str, is_locked: bool) -> PlanDisplayStatus:
    if is_locked:
        return PlanDisplayStatus.LOCKED
    if status == PlanStatus.REVIEWED:
        return PlanDisplayStatus.READY
    return PlanDisplayStatus.DRAFT


class PlanSummary(BaseModel):
    id: int
    title: str
    status: PlanStatus
    display_status: PlanDisplayStatus
    is_locked: bool = Field(
        description="True once the check-in of a session that uses the plan is closed; "
        "a locked plan never changes (duplicate it instead)"
    )
    target_duration_min: int | None = Field(description="Planned class length; empty only in a draft")
    duration_sec: int = Field(ge=0, description="Calculated from the items, as in the BR8 check")
    item_count: int = Field(ge=0, description="Number of items (a left/right pair counts as two)")
    used_count: int = Field(ge=0, description="Sessions of the plan with the check-in closed")
    last_used_at: datetime | None = Field(description="Start of the latest session in the past")
    updated_at: datetime


class PlanExercise(BaseModel):
    id: int
    name: str
    mode: ExerciseMode
    difficulty: int
    is_symmetric: bool
    rep_duration_sec: int
    is_active: bool


class PlanItemOut(BaseModel):
    id: int
    phase: Phase
    position: int = Field(ge=1, description="Order within the phase, from 1")
    side: Side
    reps_count: int = Field(
        gt=0, description="Per side for an asymmetric exercise, total for a symmetric one"
    )
    duration_sec: int = Field(gt=0)
    exercise: PlanExercise


class PlanDetail(PlanSummary):
    notes: str | None
    created_at: datetime
    items: list[PlanItemOut] = Field(description="In class order: warm-up, main, cool-down, then position")
