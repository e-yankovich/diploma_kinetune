"""API data models (Pydantic) of the recommendations of a session (US4.1–US4.3)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.session import SessionStatus


class RecommendationForm(StrEnum):
    ALTERNATIVE = "alternative"  # BR9: offered next to the original for those who need it
    REPLACEMENT = "replacement"  # BR10: one variant for the whole group


class CheckinFactor(StrEnum):
    DISCOMFORT = "discomfort"
    LOW_ENERGY = "low_energy"
    POOR_SLEEP = "poor_sleep"


class Decision(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"


class DecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision = Field(description='accepted ("Remind in class" for a warning) or declined ("Skip")')


class ExplanationSource(StrEnum):
    TEMPLATE = "template"
    LLM = "llm"


class FactorCount(BaseModel):
    factor: CheckinFactor
    body_area_id: int | None = Field(description="Only for discomfort")
    body_area_name: str | None = Field(description="Only for discomfort, e.g. Knee")
    count: int = Field(ge=1, description="Participants who reported it")


class RecommendedExercise(BaseModel):
    id: int
    name: str
    is_symmetric: bool = Field(description="false: with side both the sides alternate")


class RecommendedPlace(BaseModel):
    """The place in the plan: one item, or a left/right pair of one exercise in one phase."""

    plan_item_id: int
    pair_plan_item_id: int | None = Field(description="The other side of a left/right pair")
    phase: str
    side: str = Field(description="Side of the first item: both, left or right")
    exercise: RecommendedExercise
    reps_count: int = Field(description="Repetitions of the first item in the plan")
    pair_reps_count: int | None


class RecommendationCard(BaseModel):
    id: int
    rule_id: int = Field(description="9 alternative, 10 replacement, 11 warning (no candidate found)")
    form: RecommendationForm
    is_warning: bool = Field(description="No suitable candidate: general advice only (BR11)")
    place: RecommendedPlace
    candidate: RecommendedExercise | None
    candidate_reps_count: int | None = Field(
        description="Repetitions of the candidate: those of the original, or changed to keep the "
        "class within its target ±5 min"
    )
    pair_candidate_reps_count: int | None = Field(description="The same for the other side of a pair")
    affected_count: int = Field(ge=0, description="The highest count of its factors")
    factors: list[FactorCount] = Field(description="Strongest first")
    explanation: str
    explanation_source: ExplanationSource
    decision: Decision | None = Field(description="null while the coach has not decided")


class SessionRecommendations(BaseModel):
    """All recommendations of a session in class order. Not paginated: at most one per place of
    the plan, so the list is bounded by the plan size (about 20 items)."""

    session_id: int
    status: SessionStatus
    base_count: int = Field(ge=0, description="Participants present, or the check-ins if more")
    checkin_count: int = Field(ge=0)
    most_of_main_part_affected: bool = Field(
        description="More than half of the main part has a recommendation: the coach sees a notice"
    )
    items: list[RecommendationCard]
