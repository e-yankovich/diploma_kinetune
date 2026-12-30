"""The AI set of recommendations of a session (US4.4, US4.5): start a run, watch it, save its set.

A run works in the background: the coach can decide on the Rules set meanwhile, and the screen
asks for the state. Three short transactions, none open while the model thinks:
1. start: the session row is locked, the run is saved as "running";
2. every tool call is saved as it happens (the log, and the steps on the screen);
3. finish: the session row is locked again and the set replaces the earlier AI set, if the class
   is still being prepared with the same number of participants; else the run is "outdated".
After an error or the time limit only the status is saved: the Rules set is never touched (NFR9).
"""

import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.errors import (
    AgentRunningError,
    AiDecisionsExistError,
    AiUnavailableError,
    NotFoundError,
    NothingToRecommendError,
    SessionNotEditableError,
)
from app.repositories.agent_repository import AgentRepository, RunRow
from app.repositories.recommendation_repository import RecommendationRepository
from app.repositories.session_repository import SessionRepository
from app.schemas.recommendation import AgentRunInfo, AgentRunStatus, AgentState, AgentStep
from app.schemas.session import RecommendationSet, SessionStatus
from app.services.llm import LlmClient
from app.services.recommendation_agent import AgentInput, AgentRun, RunStatus, ToolCallLog, run_agent
from app.services.recommendation_service import RecommendationService

logger = logging.getLogger("kinetune.agent")

# a run older than this has lost its process (a restart): it counts as failed
GIVE_UP_AFTER = timedelta(seconds=90)


@dataclass(frozen=True)
class Work:
    data: AgentInput
    participants_present: int | None


class AgentService:
    def __init__(
        self,
        runs: AgentRepository,
        recommendations: RecommendationRepository,
        sessions: SessionRepository,
        client: LlmClient | None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._runs = runs
        self._recommendations = recommendations
        self._sessions = sessions
        self._client = client
        self._now = clock

    # ---- the requests of the coach ----

    async def state(self, coach_id: int, session_id: int) -> AgentState:
        if await self._sessions.get_session(coach_id, session_id) is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        run = await self._runs.latest_run(session_id)
        return AgentState(
            is_available=self._client is not None,
            has_set=await self._recommendations.agent_answer(session_id) is not None,
            run=self._info(run) if run else None,
        )

    async def start(
        self, coach_id: int, session_id: int, wish: str | None, confirm_replace: bool
    ) -> tuple[int, AgentState]:
        """Saves a new run; the caller starts `work` with its id."""
        if self._client is None:
            raise AiUnavailableError()
        session = await self._sessions.lock_session(coach_id, session_id)
        if session is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        if session.status != SessionStatus.CLOSED:
            raise SessionNotEditableError(
                f"The agent works on session {session_id} only after the check-in is closed and before "
                "the preparation is finished"
            )
        if not await self._recommendations.list_for_session(session_id, RecommendationSet.RULES):
            raise NothingToRecommendError(session_id)
        last = await self._runs.latest_run(session_id)
        if last and last.status == RunStatus.RUNNING:
            if not self._is_lost(last):
                raise AgentRunningError(session_id)
            await self._runs.finish_run(last.id, RunStatus.ERROR)
        if not confirm_replace and await self._recommendations.has_decisions(
            session_id, RecommendationSet.AI
        ):
            raise AiDecisionsExistError(session_id)
        run_id = await self._runs.create_run(session_id, self._client.model, wish)
        await self._sessions.commit()
        return run_id, await self.state(coach_id, session_id)

    def _is_lost(self, run: RunRow) -> bool:
        return self._now() - run.started_at > GIVE_UP_AFTER

    def _info(self, run: RunRow) -> AgentRunInfo:
        lost = run.status == RunStatus.RUNNING and self._is_lost(run)
        return AgentRunInfo(
            id=run.id,
            status=AgentRunStatus.ERROR if lost else run.status,
            wish=run.wish,
            started_at=run.started_at,
            finished_at=run.finished_at,
            steps=[AgentStep(tool=tool, is_error=is_error) for tool, is_error in run.steps],
        )

    # ---- the steps of a run ----

    async def load(self, run_id: int) -> Work | None:
        job = await self._runs.job(run_id)
        session = await self._sessions.get_session(job.coach_id, job.session_id) if job else None
        if job is None or session is None:
            return None
        service = RecommendationService(self._recommendations, self._sessions)
        data = await service.calculation_input(job.session_id, job.plan_id, job.wish)
        return Work(data, session.participants_present) if data else None

    async def save_call(self, run_id: int, call: ToolCallLog) -> None:
        await self._runs.add_call(run_id, call)
        await self._sessions.commit()

    async def finish(self, run_id: int, run: AgentRun, participants_present: int | None) -> RunStatus:
        """Saves the end of the run, with the set if there is one. Returns the saved status."""
        job = await self._runs.job(run_id)
        if job is None:
            return RunStatus.OUTDATED
        session = await self._sessions.lock_session(job.coach_id, job.session_id)
        status, result = run.status, run.result
        if result and (
            session is None
            or session.status != SessionStatus.CLOSED
            or session.participants_present != participants_present
        ):
            status, result = RunStatus.OUTDATED, None
        if not await self._runs.finish_run(run_id, status, result.wish_answer if result else None):
            return RunStatus.OUTDATED
        if result:
            await self._recommendations.delete_for_session(job.session_id, RecommendationSet.AI)
            await self._recommendations.insert(job.session_id, result.recommendations, run_id)
            await self._runs.add_notes(run_id, result.notes)
        await self._sessions.commit()
        return status


async def work(
    run_id: int, client: LlmClient, open_service: Callable[[], AbstractAsyncContextManager[AgentService]]
) -> None:
    """The background part of a run. `open_service` gives a service with its own database session,
    so no connection is held while the model thinks. Never raises: nobody waits for it."""
    try:
        async with open_service() as service:
            loaded = await service.load(run_id)
        if loaded is None:
            run, present = AgentRun(client.model), None
        else:

            async def on_call(call: ToolCallLog) -> None:
                async with open_service() as service:
                    await service.save_call(run_id, call)

            run = await run_agent(client, loaded.data, on_call=on_call)
            present = loaded.participants_present
        async with open_service() as service:
            await service.finish(run_id, run, present)
    except Exception as error:  # the run stays "running" and is given up after GIVE_UP_AFTER
        logger.error("the result of the agent could not be saved", exc_info=error)
