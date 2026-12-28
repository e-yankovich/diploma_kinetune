"""API data models (Pydantic) of the group history (US6.2): completed classes, group counts only."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.session import DiscomfortCount


class GroupListItem(BaseModel):
    group_name: str = Field(description="As written in the latest session")
    class_count: int = Field(ge=0, description="Completed classes (status done)")
    last_class_at: datetime | None = Field(description="Start of the latest completed class")
    next_session_at: datetime | None = Field(description="Start of the next planned session")


class GroupFactorKind(StrEnum):
    """What participants report in the check-in (the factors of the recommendations)."""

    DISCOMFORT = "discomfort"
    LOW_ENERGY = "low_energy"
    POOR_SLEEP = "poor_sleep"


class GroupFactor(BaseModel):
    factor: GroupFactorKind
    body_area_id: int | None = Field(description="Only for discomfort")
    name: str | None = Field(description="Name of the body part; only for discomfort")
    class_count: int = Field(ge=1, description="Recent classes in which at least one participant reported it")


class GroupSummary(BaseModel):
    """Totals over the completed classes of a group and what its participants report repeatedly."""

    group_name: str = Field(description="As written in the latest completed class")
    class_count: int = Field(ge=0, description="Completed classes (status done)")
    average_present: float | None = Field(description="Participants per class; null without classes")
    checkin_share: float | None = Field(
        description="Check-ins divided by participants, 0–1, from the sums over all completed classes "
        "(as KPI K2); null without classes"
    )
    recent_class_count: int = Field(
        ge=0, description="The classes `factors` are counted in: the latest completed ones with check-ins"
    )
    factors: list[GroupFactor] = Field(description="Most frequent first; only factors that were reported")


class AcceptedChangeKind(StrEnum):
    REPLACEMENT = "replacement"  # done instead of the original (BR10)
    ALTERNATIVE = "alternative"  # shown next to the original (BR9)
    ADVICE = "advice"  # an accepted warning: fewer repetitions, smaller amplitude, slower pace


class AcceptedChange(BaseModel):
    kind: AcceptedChangeKind
    exercise_name: str = Field(description="The exercise of the plan")
    new_exercise_name: str | None = Field(description="The accepted exercise; null for an advice")


class GroupSessionPlan(BaseModel):
    id: int
    title: str


class GroupSession(BaseModel):
    """One completed class: group counts and accepted recommendations, never a single answer."""

    id: int
    starts_at: datetime
    plan: GroupSessionPlan
    participants_present: int = Field(ge=0)
    checkin_count: int = Field(ge=0)
    base_count: int = Field(ge=0, description="Shares are counted from it, as in the check-in summary")
    low_energy_count: int = Field(ge=0)
    poor_sleep_count: int = Field(ge=0)
    discomfort: list[DiscomfortCount] = Field(description="Only body parts that were reported")
    accepted_changes: list[AcceptedChange] = Field(description="In class order")
