"""API data models (Pydantic) of sessions and the check-in summary (US3.1–US3.5)."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.plan import Phase, PlanDisplayStatus, PlanStatus, PlanWarning, Side

GROUP_MAX = 80
PRESENT_MAX = 200

GroupName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=GROUP_MAX),
    Field(description="Free text label of the group, e.g. Tuesday evening"),
]
Present = Annotated[
    int,
    Field(ge=1, le=PRESENT_MAX, description="Number of participants at the class when the check-in closes"),
]
StartsAt = Annotated[
    AwareDatetime,
    Field(description="Start of the class with a time zone offset, e.g. 2026-12-22T19:00:00+02:00"),
]


class SessionStatus(StrEnum):
    """Status stored in the database: open -> closed -> reviewed -> done."""

    OPEN = "open"  # the check-in link works
    CLOSED = "closed"  # check-in closed, participants present entered; the coach prepares the class
    REVIEWED = "reviewed"  # every recommendation has a decision ("Finish preparation")
    DONE = "done"  # the class is over


class SessionDisplayStatus(StrEnum):
    """Status shown to the coach, calculated from the status, the day and the planned end."""

    SCHEDULED = "scheduled"  # open, a later day
    CHECKIN_OPEN = "checkin_open"  # open, today
    CHECKIN_CLOSED = "checkin_closed"  # closed
    READY = "ready"  # reviewed: ready to teach
    COMPLETED = "completed"  # done
    NOT_COMPLETED = "not_completed"  # open or closed after the planned end: the coach has to act


class SessionScope(StrEnum):
    UPCOMING = "upcoming"  # not done and the planned end is still ahead; soonest first
    PAST = "past"  # done, or the planned end has passed; latest first


class SessionPlan(BaseModel):
    id: int
    title: str
    status: PlanStatus
    display_status: PlanDisplayStatus
    duration_sec: int = Field(ge=0, description="Calculated from the plan items")
    item_count: int = Field(ge=0)


class SessionSummary(BaseModel):
    id: int
    group_name: str
    starts_at: datetime
    ends_at: datetime = Field(description="Planned end: start + calculated duration of the plan")
    status: SessionStatus
    display_status: SessionDisplayStatus
    checkin_count: int = Field(ge=0, description="Number of check-ins received (only the count)")
    plan: SessionPlan


class RecommendationSet(StrEnum):
    RULES = "rules"  # chosen and explained by the rules
    AI = "ai"  # chosen by the agent among the exercises the rules allow, with its own texts


class SessionDetail(SessionSummary):
    checkin_token: str = Field(
        description="Part of the participant link /c/{checkin_token}; random, 43 characters"
    )
    checkin_closed_at: datetime | None
    participants_present: int | None = Field(description="Entered when the check-in is closed")
    recommendation_set: RecommendationSet = Field(
        description="The set of recommendations the class uses, chosen when the preparation is "
        "finished; rules until then"
    )
    created_at: datetime


class CheckinCount(BaseModel):
    """What the live counter polls: only the number, never the answers."""

    count: int = Field(ge=0)
    status: SessionStatus


class DiscomfortCount(BaseModel):
    body_area_id: int
    code: str
    name: str
    count: int = Field(ge=0)


class CheckinSummary(BaseModel):
    """Aggregated answers of one session (US3.4): counts only, never an individual check-in."""

    session_id: int
    status: SessionStatus
    checkin_count: int = Field(ge=0)
    participants_present: int | None
    base_count: int = Field(
        ge=0,
        description="The number shares are counted from: participants present, or the number of "
        "check-ins when it is higher or the number present is not entered yet",
    )
    checkins_exceed_present: bool = Field(
        description="More check-ins than participants present: the coach sees a warning"
    )
    low_energy_count: int = Field(ge=0)
    poor_sleep_count: int = Field(ge=0)
    discomfort: list[DiscomfortCount] = Field(description="Every body part of the check-in form")


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionCreate(_Request):
    plan_id: int = Field(gt=0, description="A ready plan of the coach (status reviewed, also locked)")
    group_name: GroupName
    starts_at: StartsAt


class SessionUpdate(_Request):
    """Only the fields sent change. Plan, group and time only while the check-in is open;
    participants present only after the check-in is closed, before "Finish preparation"."""

    plan_id: int | None = Field(default=None, gt=0)
    group_name: GroupName | None = None
    starts_at: StartsAt | None = None
    participants_present: Present | None = None
    confirm_recalculation: bool = Field(
        default=False,
        description="A new participants_present recalculates the recommendations and deletes the "
        "coach's decisions: with decisions present it is refused (409 decisions_exist) unless true",
    )


class SessionClose(_Request):
    participants_present: Present


class PreparationFinish(_Request):
    confirm_warnings: bool = Field(
        default=False,
        description='"Finish anyway": the coach has seen the new warnings of the session plan',
    )
    recommendation_set: RecommendationSet = Field(
        default=RecommendationSet.RULES,
        description="The set the class uses; only its recommendations need decisions",
    )


class PreparationFinishResult(BaseModel):
    session: SessionDetail = Field(description="reviewed when finished, still closed when not")
    warnings: list[PlanWarning] = Field(
        description="New warnings of the concrete session plan (BR1–BR8) that the plan itself did "
        "not have; empty = nothing new"
    )


class ClassFinish(_Request):
    participants_present: Present | None = Field(
        default=None,
        description="Only for a class without check-ins that is still open: how many people came "
        '(required then). A session after "Finish preparation" already has the number',
    )


# ---- the class view (US5.2): the concrete plan of a session ----


class ClassExercise(BaseModel):
    id: int
    name: str
    is_symmetric: bool


class ClassVersion(BaseModel):
    """An accepted alternative (BR9): shown next to the original, both for the whole group."""

    exercise: ClassExercise
    reps_count: int = Field(gt=0)
    duration_sec: int = Field(gt=0)


class ClassItem(BaseModel):
    plan_item_id: int
    phase: Phase
    position: int = Field(ge=1, description="Order within the phase, from 1")
    side: Side
    exercise: ClassExercise = Field(description="The exercise done: the candidate of an accepted replacement")
    reps_count: int = Field(gt=0)
    duration_sec: int = Field(gt=0)
    replaced_exercise: ClassExercise | None = Field(
        description="The exercise of the plan when an accepted replacement took its place (no mark in the UI)"
    )
    alternatives: list[ClassVersion] = Field(description="Accepted alternatives, shown next to this exercise")
    keep_in_mind: bool = Field(
        description="An accepted warning: fewer repetitions, a smaller amplitude, a slower pace"
    )


class SessionClassPlan(BaseModel):
    """The plan of the class with the coach's decisions (view v_session_plan). Any session status;
    before the check-in is closed it is the plan itself. No participant data (US5.2 AC1)."""

    session_id: int
    status: SessionStatus
    duration_sec: int = Field(ge=0, description="Sum of the items (alternatives not counted)")
    items: list[ClassItem] = Field(description="In class order: warm-up, main part, cool-down")
