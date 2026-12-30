"""ORM models of the recommendations BR9–BR11 and the coach's decisions (US4.1–US5.1).

The tables are created and changed only by the migrations in db/ (0001, 0006,
0007, 0011). A recommendation belongs to one session and one place of its plan: an
item, or a left/right pair of one exercise in one phase (`pair_plan_item_id`).
`agent_run_id` tells the set: empty = Rules, filled = AI.
Consistency rules (DQ01, DQ02, DQ33, DQ41, DQ43) are database triggers as well.
"""

from datetime import datetime

from sqlalchemy import ARRAY, Boolean, Column, DateTime, ForeignKey, Integer, SmallInteger, Table, Text
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SCHEMA, Base
from app.models.plan import PHASE, SIDE

# PostgreSQL enum types created by migrations 0001 and 0007 (create_type=False: never created here)
RECOMMENDATION_FORM = ENUM(
    "alternative", "replacement", name="recommendation_form", schema=SCHEMA, create_type=False
)
EXPLANATION_SOURCE = ENUM("template", "llm", name="explanation_source", schema=SCHEMA, create_type=False)
DECISION_TYPE = ENUM("accepted", "declined", name="decision_type", schema=SCHEMA, create_type=False)
CHECKIN_FACTOR = ENUM(
    "discomfort", "low_energy", "poor_sleep", name="checkin_factor", schema=SCHEMA, create_type=False
)


class Recommendation(Base):
    __tablename__ = "recommendation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.session.id"))
    plan_item_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.plan_item.id"))
    pair_plan_item_id: Mapped[int | None] = mapped_column(ForeignKey(f"{SCHEMA}.plan_item.id"))
    rule_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.rule.id"))
    form: Mapped[str] = mapped_column(RECOMMENDATION_FORM)
    is_warning: Mapped[bool] = mapped_column(Boolean)
    candidate_exercise_id: Mapped[int | None] = mapped_column(ForeignKey(f"{SCHEMA}.exercise.id"))
    candidate_reps_count: Mapped[int | None] = mapped_column(SmallInteger)
    pair_candidate_reps_count: Mapped[int | None] = mapped_column(SmallInteger)
    affected_count: Mapped[int] = mapped_column(SmallInteger)
    explanation: Mapped[str] = mapped_column(Text)
    explanation_source: Mapped[str] = mapped_column(EXPLANATION_SOURCE)
    agent_run_id: Mapped[int | None] = mapped_column(ForeignKey(f"{SCHEMA}.agent_run.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RecommendationFactor(Base):
    """A check-in factor of a recommendation with the number of participants (0007)."""

    __tablename__ = "recommendation_factor"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recommendation_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.recommendation.id"))
    factor: Mapped[str] = mapped_column(CHECKIN_FACTOR)
    body_area_id: Mapped[int | None] = mapped_column(ForeignKey(f"{SCHEMA}.body_area.id"))
    affected_count: Mapped[int] = mapped_column(SmallInteger)


class RecommendationDecision(Base):
    __tablename__ = "recommendation_decision"

    recommendation_id: Mapped[int] = mapped_column(
        ForeignKey(f"{SCHEMA}.recommendation.id"), primary_key=True
    )
    decision: Mapped[str] = mapped_column(DECISION_TYPE)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# View v_used_recommendation (0011): the recommendations of the set the class uses.
v_used_recommendation = Table("v_used_recommendation", Base.metadata, Column("id", Integer))

# View v_session_plan (migrations 0001, 0007, 0011): the concrete plan of a session = the plan
# with the accepted replacements (the candidate and its repetitions); accepted alternatives
# are listed next to the original. Input of the session check before "Finish preparation".
v_session_plan = Table(
    "v_session_plan",
    Base.metadata,
    Column("session_id", Integer),
    Column("plan_id", Integer),
    Column("plan_item_id", Integer),
    Column("seq", Integer),
    Column("phase", PHASE),
    Column("position", SmallInteger),
    Column("exercise_id", Integer),
    Column("original_exercise_id", Integer),
    Column("is_replaced", Boolean),
    Column("replacement_recommendation_id", Integer),
    Column("alternative_exercise_ids", ARRAY(Integer)),
    Column("side", SIDE),
    Column("reps_count", SmallInteger),
    Column("duration_sec", Integer),
    Column("original_reps_count", SmallInteger),
    Column("alternative_reps_counts", ARRAY(SmallInteger)),
)
