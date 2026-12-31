"""API data models (Pydantic) of the recommendations of a session (US4.1–US4.3)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.plan import Phase, Side
from app.schemas.session import RecommendationSet, SessionStatus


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
    phase: Phase
    side: Side = Field(description="Side of the first item: both, left or right")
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
    same_as_rules: bool | None = Field(
        default=None, description="AI set only: the Rules set has the same exercise at this place"
    )
    rules_candidate: RecommendedExercise | None = Field(
        default=None, description="AI set only: what the Rules set suggests here, if it is different"
    )


class AgentAnswer(BaseModel):
    wish: str | None = Field(description="What the coach asked to consider")
    wish_answer: str | None = Field(description="How the agent took the wish into account")
    notes: list[str] = Field(description="Hints about the whole class; they change nothing in the plan")


class SessionRecommendations(BaseModel):
    """All recommendations of a session in class order. Not paginated: at most one per place of
    the plan, so the list is bounded by the plan size (about 20 items)."""

    session_id: int
    set: RecommendationSet = Field(
        default=RecommendationSet.RULES, description="The set of this answer; sets are never mixed"
    )
    status: SessionStatus
    base_count: int = Field(ge=0, description="Participants present, or the check-ins if more")
    checkin_count: int = Field(ge=0)
    most_of_main_part_affected: bool = Field(
        description="More than half of the main part has a recommendation: the coach sees a notice"
    )
    items: list[RecommendationCard]
    agent: AgentAnswer | None = Field(default=None, description="AI set only")


# ---- the agent (US4.5) ----


class AgentRunStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    TIMEOUT = "timeout"
    STEP_LIMIT = "step_limit"
    ERROR = "error"
    OUTDATED = "outdated"


class AgentStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wish: str | None = Field(
        default=None,
        max_length=300,
        description="Optional: what the agent should consider today, in plain words. It is sent to the "
        "language model, so it must not name people or describe their health",
    )
    confirm_replace: bool = Field(
        default=False, description="The coach agrees to lose the decisions on the present AI set"
    )

    @field_validator("wish")
    @classmethod
    def _clean_wish(cls, value: str | None) -> str | None:
        text = " ".join((value or "").split())
        if any(ord(c) < 32 for c in text):
            raise ValueError("Control characters are not allowed")
        return text or None


class AgentStep(BaseModel):
    tool: str = Field(examples=["get_group_report"])
    is_error: bool = Field(description="The call was refused; the agent corrects it")


class AgentRunInfo(BaseModel):
    id: int
    status: AgentRunStatus = Field(
        description="running; done: the AI set is ready; timeout, step_limit, error: no new set; "
        "outdated: the class changed while the agent worked"
    )
    wish: str | None
    started_at: datetime
    finished_at: datetime | None
    steps: list[AgentStep] = Field(description="The tool calls so far, in order")


class AgentState(BaseModel):
    is_available: bool = Field(description="false: no language model is configured, only the Rules set")
    has_set: bool = Field(description="The session has an AI set (also from an earlier run)")
    run: AgentRunInfo | None = Field(description="The latest run")
