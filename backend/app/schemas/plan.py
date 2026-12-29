"""API data models (Pydantic) of training plans (US2.1, US2.2)."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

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
        gt=0,
        description="Total repetitions of the item; side `both` of an asymmetric exercise means "
        "alternating sides, so the number is even",
    )
    duration_sec: int = Field(gt=0)
    exercise: PlanExercise


class PlanDetail(PlanSummary):
    notes: str | None
    created_at: datetime
    version: str = Field(
        description="Changes with every change of the plan or its items; also sent as the ETag "
        "header. Send it back in If-Match to make sure nothing changed meanwhile"
    )
    items: list[PlanItemOut] = Field(description="In class order: warm-up, main, cool-down, then position")


# ---------------------------------------------------------------------
# Requests of the plan builder. Autosave: one short request per action
# (decided 15 Dec 2026); every write answers with the whole plan, so the
# client always shows the recalculated durations (US2.1 AC1).
# ---------------------------------------------------------------------

TITLE_MAX = 120
NOTES_MAX = 2000
TARGET_MAX_MIN = 240
REPS_MAX = 200

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX)]
Notes = Annotated[str, StringConstraints(max_length=NOTES_MAX)]
TargetMinutes = Annotated[int, Field(ge=1, le=TARGET_MAX_MIN, description="Planned class length, minutes")]
Reps = Annotated[
    int,
    Field(
        ge=1,
        le=REPS_MAX,
        description="Total repetitions of the item; even for an asymmetric exercise with side `both` "
        "(alternating sides). The item duration follows from it",
    ),
]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")  # an unknown field is a client error (422)


class PlanCreate(_Request):
    title: Title
    notes: Notes | None = None
    target_duration_min: TargetMinutes | None = None


class PlanUpdate(_Request):
    """Only the fields sent are changed; `null` clears notes or the target duration."""

    title: Title | None = None
    notes: Notes | None = None
    target_duration_min: TargetMinutes | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> "PlanUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("title cannot be null")
        return self


class PlanItemCreate(_Request):
    exercise_id: int = Field(gt=0)
    phase: Phase
    position: int | None = Field(
        default=None, ge=1, description="Place in the phase, from 1; empty = at the end of the phase"
    )
    side: Side = Field(
        default=Side.BOTH,
        description="`both` of an asymmetric exercise = alternating sides; "
        "`left` or `right` (asymmetric exercises only) also adds the other side "
        "right after it with the same reps",
    )
    reps_count: Reps


class PlanItemUpdate(_Request):
    """Change reps or side, or move the item: `phase` and/or `position` (empty position = end)."""

    phase: Phase | None = None
    position: int | None = Field(default=None, ge=1)
    side: Side | None = None
    reps_count: Reps | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> "PlanItemUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class PlanCopyCreate(_Request):
    title: Title | None = Field(default=None, description='Empty = the title plus " (copy)"')


# ---------------------------------------------------------------------
# Plan check BR1–BR8 (US2.2) and finishing a plan
# ---------------------------------------------------------------------


class PlanWarning(BaseModel):
    rule_id: int = Field(ge=1, le=8, description="BR1–BR8; not shown in the UI (the message names the rule)")
    message: str = Field(description="What is wrong, in words, with the exercise names")
    item_ids: list[int] = Field(description="Plan items the warning is about (empty for the whole plan)")


class PlanCheck(BaseModel):
    plan_id: int
    version: str = Field(description="Version of the plan that was checked")
    warnings: list[PlanWarning] = Field(description='Empty = "No issues found" (US2.2 AC3)')


class PlanFinish(_Request):
    confirm_warnings: bool = Field(
        default=False,
        description='"Finish anyway": the coach has seen the warnings and the plan becomes ready',
    )


class PlanFinishResult(BaseModel):
    plan: PlanDetail
    warnings: list[PlanWarning] = Field(description="The result of the check that was run")
