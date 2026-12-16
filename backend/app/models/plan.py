"""ORM models of plans and their items.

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


class AppUser(Base):
    """The columns the backend reads for login and the current coach.

    password_changed_at is set only by a database trigger (migration 0006).
    """

    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Role(Base):
    __tablename__ = "role"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(32))


class UserRole(Base):
    """Roles of an account; the backend inserts the coach role for a new account (account script)."""

    __tablename__ = "user_role"

    user_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.app_user.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.role.id"), primary_key=True)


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
