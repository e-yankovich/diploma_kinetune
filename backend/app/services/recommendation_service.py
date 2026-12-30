"""The recommendations of a session (US4.1–US4.3): calculated, saved and read.

The calculation is the pure function `recommend()` (recommendation_engine).
It runs inside the transaction that closes the check-in (T2) or changes the
number of participants present (T10), so the coach never sees a closed
session without its recommendations, or a new number with old ones. The
LLM is not called here: every recommendation gets its template explanation.

A session can have a second set, AI (agent_service): the same places, the
exercise chosen and explained by the agent. The sets are never mixed: a list,
the check before "Finish preparation" and the class use one of them.

Decisions (T4): one per recommendation, warnings too ("Remind in class" = accepted,
"Skip" = declined), only while the class is being prepared (session closed).
Undo deletes the decision; from "Finish preparation" on decisions are final
(the database refuses the delete as well, DQ41).
"""

from app.core.errors import AlreadyDecidedError, NotFoundError, SessionNotEditableError
from app.repositories.recommendation_repository import RecommendationRepository, RecommendationRow
from app.repositories.session_repository import LockedSession, SessionRepository
from app.schemas.plan import PlanWarning
from app.schemas.recommendation import (
    AgentAnswer,
    Decision,
    FactorCount,
    RecommendationCard,
    RecommendationSet,
    RecommendedExercise,
    RecommendedPlace,
    SessionRecommendations,
)
from app.schemas.session import SessionStatus
from app.services.plan_check import check_plan
from app.services.recommendation_agent import AgentInput
from app.services.recommendation_engine import Counts, most_of_main_part_affected


def _card(r: RecommendationRow) -> RecommendationCard:
    return RecommendationCard(
        id=r.id,
        rule_id=r.rule_id,
        form=r.form,
        is_warning=r.is_warning,
        place=RecommendedPlace(
            plan_item_id=r.plan_item_id,
            pair_plan_item_id=r.pair_plan_item_id,
            phase=r.phase,
            side=r.side,
            exercise=RecommendedExercise(
                id=r.exercise_id, name=r.exercise_name, is_symmetric=r.exercise_is_symmetric
            ),
            reps_count=r.reps_count,
            pair_reps_count=r.pair_reps_count,
        ),
        candidate=RecommendedExercise(
            id=r.candidate_id, name=r.candidate_name, is_symmetric=r.candidate_is_symmetric
        )
        if r.candidate_id
        else None,
        candidate_reps_count=r.candidate_reps_count,
        pair_candidate_reps_count=r.pair_candidate_reps_count,
        affected_count=r.affected_count,
        factors=[
            FactorCount(
                factor=f.factor, body_area_id=f.body_area_id, body_area_name=f.body_area_name, count=f.count
            )
            for f in r.factors
        ],
        explanation=r.explanation,
        explanation_source=r.explanation_source,
        decision=r.decision,
    )


def _compare(cards: list[RecommendationCard], rules: list[RecommendationCard]) -> None:
    """Marks where the AI set differs from the Rules set (both have the same places)."""
    by_place = {r.place.plan_item_id: r.candidate for r in rules}
    for card in cards:
        other = by_place.get(card.place.plan_item_id)
        card.same_as_rules = (other and other.id) == (card.candidate and card.candidate.id)
        card.rules_candidate = None if card.same_as_rules else other


class RecommendationService:
    def __init__(self, repository: RecommendationRepository, sessions: SessionRepository) -> None:
        self._repo = repository
        self._sessions = sessions

    async def calculation_input(
        self, session_id: int, plan_id: int, wish: str | None = None
    ) -> AgentInput | None:
        """What the rules and the agent calculate with; None without check-ins."""
        summary, areas = await self._sessions.checkin_summary(session_id)
        if summary.checkin_count == 0:
            return None
        data = await self._repo.engine_input(plan_id)
        counts = Counts(
            base=summary.base_count,
            checkins=summary.checkin_count,
            low_energy=summary.low_energy_count,
            poor_sleep=summary.poor_sleep_count,
            discomfort={a.body_area_id: a.count for a in areas},
        )
        return AgentInput(
            data.items,
            data.exercises,
            data.edges,
            counts,
            data.target_duration_min,
            data.templates,
            {a.body_area_id: a.name for a in areas},
            wish,
        )

    async def generate(self, session_id: int, plan_id: int) -> int:
        """Calculate and save the Rules set (no commit: the caller's transaction).
        Returns how many were saved; none without check-ins."""
        data = await self.calculation_input(session_id, plan_id)
        if data is None:
            return 0
        found = [place.selected for place in data.walk()]
        await self._repo.insert(session_id, found)
        return len(found)

    async def recalculate(self, session_id: int, plan_id: int) -> int:
        """Replace the recommendations of a closed session. Both sets and their decisions are
        deleted: the AI set was chosen for the old number."""
        await self._repo.delete_for_session(session_id)
        return await self.generate(session_id, plan_id)

    async def list_for_session(
        self, coach_id: int, session_id: int, which: RecommendationSet = RecommendationSet.RULES
    ) -> SessionRecommendations:
        session = await self._sessions.get_session(coach_id, session_id)
        if session is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        summary, _ = await self._sessions.checkin_summary(session_id)
        rows = await self._repo.list_for_session(session_id, which)
        cards = [_card(r) for r in rows]
        agent = None
        if which == RecommendationSet.AI:
            answer = await self._repo.agent_answer(session_id)
            if answer is None:
                raise NotFoundError(f"Session {session_id} has no AI set of recommendations")
            agent = AgentAnswer(wish=answer.wish, wish_answer=answer.wish_answer, notes=answer.notes)
            rules = await self._repo.list_for_session(session_id, RecommendationSet.RULES)
            _compare(cards, [_card(r) for r in rules])
        items = await self._repo.plan_items(session.plan_id)
        affected = {r.plan_item_id for r in rows} | {r.pair_plan_item_id for r in rows if r.pair_plan_item_id}
        return SessionRecommendations(
            session_id=session_id,
            set=which,
            status=session.status,
            base_count=summary.base_count,
            checkin_count=summary.checkin_count,
            most_of_main_part_affected=most_of_main_part_affected(items, affected),
            items=cards,
            agent=agent,
        )

    async def has_decisions(self, session_id: int) -> bool:
        return await self._repo.has_decisions(session_id)

    async def undecided_count(self, session_id: int, which: RecommendationSet) -> int:
        return await self._repo.undecided_count(session_id, which)

    async def has_ai_set(self, session_id: int) -> bool:
        return await self._repo.agent_answer(session_id) is not None

    # ---- decisions ----

    async def decide(
        self, coach_id: int, session_id: int, recommendation_id: int, decision: Decision
    ) -> SessionRecommendations:
        """Accept or decline (T4). A second decision is refused: Undo first."""
        await self._preparing(coach_id, session_id)
        state = await self._repo.decision_state(session_id, recommendation_id)
        if state is None:
            raise NotFoundError(f"Recommendation {recommendation_id} does not exist in session {session_id}")
        if state.decision is not None or not await self._repo.insert_decision(recommendation_id, decision):
            raise AlreadyDecidedError(recommendation_id)
        await self._sessions.commit()
        return await self.list_for_session(coach_id, session_id, state.set)

    async def undo(self, coach_id: int, session_id: int, recommendation_id: int) -> SessionRecommendations:
        """Delete the decision; without one nothing changes (the same answer for a repeated Undo)."""
        await self._preparing(coach_id, session_id)
        state = await self._repo.decision_state(session_id, recommendation_id)
        if state is None:
            raise NotFoundError(f"Recommendation {recommendation_id} does not exist in session {session_id}")
        if state.decision is not None:
            await self._repo.delete_decision(recommendation_id)
            await self._sessions.commit()
        return await self.list_for_session(coach_id, session_id, state.set)

    async def _preparing(self, coach_id: int, session_id: int) -> LockedSession:
        """The session row locked (decisions of one session wait for each other and for
        "Finish preparation"); decisions change only while the session is closed."""
        session = await self._sessions.lock_session(coach_id, session_id)
        if session is None:
            raise NotFoundError(f"Session {session_id} does not exist")
        if session.status != SessionStatus.CLOSED:
            raise SessionNotEditableError(
                f"Decisions of session {session_id} change only after the check-in is closed and "
                "before the preparation is finished"
            )
        return session

    # ---- the session check before "Finish preparation" ----

    async def new_session_warnings(self, session_id: int, plan_id: int) -> list[PlanWarning]:
        """BR1–BR8 on the concrete plan of the session (v_session_plan) once more, a safety net:
        the warnings the plan itself did not have (the coach saw those when finishing the plan).
        A warning is the same when it names the same rule and the same plan items."""
        target = await self._repo.target_duration(plan_id)
        templates = await self._repo.check_templates()
        known = {
            (w.rule_id, frozenset(w.item_ids))
            for w in check_plan(await self._repo.plan_check_items(plan_id), target, templates)
        }
        found = check_plan(await self._repo.session_check_items(session_id), target, templates)
        return [
            PlanWarning(rule_id=w.rule_id, message=w.message, item_ids=w.item_ids)
            for w in found
            if (w.rule_id, frozenset(w.item_ids)) not in known
        ]
