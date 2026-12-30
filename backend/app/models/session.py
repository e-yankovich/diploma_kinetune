"""ORM models of sessions (classes) and the anonymous check-ins (US3.1–US3.5).

The tables are created and changed only by the migrations in db/. The life
cycle rules (status order, what can change and when, check-ins only while
the check-in is open) are database triggers as well (migrations 0001, 0006).
A check-in has no personal data: no name, no contact, no IP address (LR1).
"""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Table
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SCHEMA, Base

# PostgreSQL enum types created by migration 0001 (create_type=False: never created here)
SESSION_STATUS = ENUM(
    "open", "closed", "reviewed", "done", name="session_status", schema=SCHEMA, create_type=False
)
# the set of recommendations the class uses (0011)
RECOMMENDATION_SET = ENUM("rules", "ai", name="recommendation_set", schema=SCHEMA, create_type=False)
# at most this many check-ins per session (decided 15 Dec 2026: the same number as the
# load target of the NFR, 30 check-ins per session); the next participant sees "closed"
MAX_CHECKINS = 30

ENERGY_LEVEL = ENUM("low", "normal", "high", name="energy_level", schema=SCHEMA, create_type=False)


class TrainingSession(Base):
    """A class (table "session"); named so to avoid confusion with the database session."""

    __tablename__ = "session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coach_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.app_user.id"))
    plan_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.plan.id"))
    group_name: Mapped[str] = mapped_column(String(80))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(SESSION_STATUS)
    checkin_token: Mapped[str] = mapped_column(String(43))
    checkin_closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    participants_present: Mapped[int | None] = mapped_column(SmallInteger)
    recommendation_set: Mapped[str] = mapped_column(RECOMMENDATION_SET, server_default="rules")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Checkin(Base):
    __tablename__ = "checkin"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.session.id"))
    energy: Mapped[str] = mapped_column(ENERGY_LEVEL)
    poor_sleep: Mapped[bool] = mapped_column(Boolean)
    language: Mapped[str] = mapped_column(String(2))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CheckinDiscomfort(Base):
    __tablename__ = "checkin_discomfort"

    checkin_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.checkin.id"), primary_key=True)
    body_area_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.body_area.id"), primary_key=True)


# Views of migration 0005: only aggregated counts of the check-ins (US3.4).
v_checkin_summary = Table(
    "v_checkin_summary",
    Base.metadata,
    Column("session_id", Integer),
    Column("status", SESSION_STATUS),
    Column("participants_present", SmallInteger),
    Column("checkin_count", Integer),
    Column("base_count", Integer),
    Column("checkins_exceed_present", Boolean),
    Column("low_energy_count", Integer),
    Column("poor_sleep_count", Integer),
)

v_checkin_discomfort = Table(
    "v_checkin_discomfort",
    Base.metadata,
    Column("session_id", Integer),
    Column("body_area_id", SmallInteger),
    Column("body_area_code", String),
    Column("body_area_name", String),
    Column("discomfort_count", Integer),
)
