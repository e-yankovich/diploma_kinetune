"""ORM models of plans, their items and the session columns the plan pages need.

The tables are created and changed only by the migrations in db/; the plan
rules (status order, lock, paired sides) are database triggers as well.
"""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Table, Text
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SCHEMA, Base

# PostgreSQL enum types created by migration 0001 (create_type=False: never created here)
PLAN_STATUS = ENUM("draft", "completed", "reviewed", name="plan_status", schema=SCHEMA, create_type=False)
PHASE = ENUM("warm_up", "main", "cool_down", name="phase", schema=SCHEMA, create_type=False)
SIDE = ENUM("left", "right", "both", name="side", schema=SCHEMA, create_type=False)
SESSION_STATUS = ENUM(
    "open", "closed", "reviewed", "done", name="session_status", schema=SCHEMA, create_type=False
)


class AppUser(Base):
    """Only the columns the backend reads for the current coach (no e-mail, no hash)."""

    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean)


class Plan(Base):
    __tablename__ = "plan"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.app_user.id"))
    title: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    target_duration_min: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(PLAN_STATUS)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PlanItem(Base):
    __tablename__ = "plan_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.plan.id"))
    exercise_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.exercise.id"))
    phase: Mapped[str] = mapped_column(PHASE)
    position: Mapped[int] = mapped_column(SmallInteger)
    side: Mapped[str] = mapped_column(SIDE)
    reps_count: Mapped[int] = mapped_column(SmallInteger)


class TrainingSession(Base):
    """A class (table "session"); named so to avoid confusion with the database session."""

    __tablename__ = "session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.app_user.id"))
    plan_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.plan.id"))
    group_name: Mapped[str] = mapped_column(String(80))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(SESSION_STATUS)


# View v_plan_item (migration 0001): the plan items in class order with the
# calculated duration. item_duration_sec() in the database is the only
# implementation of the duration formula (BR8); the backend never repeats it.
v_plan_item = Table(
    "v_plan_item",
    Base.metadata,
    Column("plan_id", Integer),
    Column("plan_item_id", Integer),
    Column("seq", Integer),
    Column("phase", PHASE),
    Column("position", SmallInteger),
    Column("exercise_id", Integer),
    Column("side", SIDE),
    Column("reps_count", SmallInteger),
    Column("duration_sec", Integer),
)
