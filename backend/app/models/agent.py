"""ORM models of the recommendation agent (US4.5, migration 0011): its runs, the log of its tool
calls and its notes. The recommendations of a run are in `recommendation` (agent_run_id)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, Text
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SCHEMA, Base

AGENT_RUN_STATUS = ENUM(
    "running",
    "done",
    "timeout",
    "step_limit",
    "error",
    "outdated",
    name="agent_run_status",
    schema=SCHEMA,
    create_type=False,
)


class AgentRun(Base):
    __tablename__ = "agent_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.session.id"))
    status: Mapped[str] = mapped_column(AGENT_RUN_STATUS, server_default="running")
    model: Mapped[str] = mapped_column(Text)
    wish: Mapped[str | None] = mapped_column(Text)
    wish_answer: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentToolCall(Base):
    __tablename__ = "agent_tool_call"

    agent_run_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.agent_run.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    tool: Mapped[str] = mapped_column(Text)
    arguments: Mapped[Any] = mapped_column(JSONB)
    result: Mapped[Any] = mapped_column(JSONB)
    is_error: Mapped[bool] = mapped_column(Boolean)
    duration_ms: Mapped[int] = mapped_column(Integer)


class AgentNote(Base):
    __tablename__ = "agent_note"

    agent_run_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.agent_run.id"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    note: Mapped[str] = mapped_column(Text)
