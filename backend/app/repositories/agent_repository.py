"""Data access for the runs of the recommendation agent and the log of its tool calls (US4.5).

Writes never commit by themselves: the service commits. The recommendations of a run are
written by the recommendation repository in the same transaction.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentNote, AgentRun, AgentToolCall
from app.models.session import TrainingSession
from app.services.recommendation_agent import RunStatus, ToolCallLog


@dataclass(frozen=True)
class RunRow:
    id: int
    status: str
    wish: str | None
    started_at: datetime
    finished_at: datetime | None
    steps: list[tuple[str, bool]]  # tool, is_error


@dataclass(frozen=True)
class RunJob:
    """What a run works on."""

    coach_id: int
    session_id: int
    plan_id: int
    wish: str | None


class AgentRepository(Protocol):
    async def create_run(self, session_id: int, model: str, wish: str | None) -> int: ...
    async def latest_run(self, session_id: int) -> RunRow | None: ...
    async def job(self, run_id: int) -> RunJob | None: ...
    async def add_call(self, run_id: int, call: ToolCallLog) -> None: ...
    async def finish_run(self, run_id: int, status: RunStatus, wish_answer: str | None = None) -> bool: ...
    async def add_notes(self, run_id: int, notes: list[str]) -> None: ...


def _for_jsonb(value: Any) -> Any:
    """PostgreSQL cannot store the character U+0000, and a model may write anything."""
    return json.loads(json.dumps(value).replace("\\u0000", ""))


class SqlAlchemyAgentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_run(self, session_id: int, model: str, wish: str | None) -> int:
        return await self._session.scalar(
            insert(AgentRun).values(session_id=session_id, model=model, wish=wish).returning(AgentRun.id)
        )

    async def latest_run(self, session_id: int) -> RunRow | None:
        run = (
            await self._session.execute(
                select(AgentRun.id, AgentRun.status, AgentRun.wish, AgentRun.started_at, AgentRun.finished_at)
                .where(AgentRun.session_id == session_id)
                .order_by(AgentRun.id.desc())
                .limit(1)
            )
        ).first()
        if run is None:
            return None
        calls = await self._session.execute(
            select(AgentToolCall.tool, AgentToolCall.is_error)
            .where(AgentToolCall.agent_run_id == run.id)
            .order_by(AgentToolCall.seq)
        )
        return RunRow(
            run.id,
            run.status,
            run.wish,
            run.started_at,
            run.finished_at,
            [(c.tool, c.is_error) for c in calls],
        )

    async def job(self, run_id: int) -> RunJob | None:
        """None when the run is not running any more."""
        row = (
            await self._session.execute(
                select(TrainingSession.coach_id, TrainingSession.id, TrainingSession.plan_id, AgentRun.wish)
                .join(AgentRun, AgentRun.session_id == TrainingSession.id)
                .where(AgentRun.id == run_id, AgentRun.status == RunStatus.RUNNING)
            )
        ).first()
        return RunJob(row.coach_id, row.id, row.plan_id, row.wish) if row else None

    async def add_call(self, run_id: int, call: ToolCallLog) -> None:
        await self._session.execute(
            insert(AgentToolCall).values(
                agent_run_id=run_id,
                seq=call.seq,
                tool=_for_jsonb(call.tool),
                arguments=_for_jsonb(call.arguments),
                result=_for_jsonb(call.result),
                is_error=call.is_error,
                duration_ms=call.duration_ms,
            )
        )

    async def finish_run(self, run_id: int, status: RunStatus, wish_answer: str | None = None) -> bool:
        """False when the run was finished before (for example given up as too old)."""
        result = await self._session.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.status == RunStatus.RUNNING)
            .values(status=status, wish_answer=wish_answer, finished_at=func.now())
        )
        return bool(result.rowcount)

    async def add_notes(self, run_id: int, notes: list[str]) -> None:
        if notes:
            await self._session.execute(
                insert(AgentNote),
                [{"agent_run_id": run_id, "position": n, "note": t} for n, t in enumerate(notes, start=1)],
            )
