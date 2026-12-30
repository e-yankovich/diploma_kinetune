"""Data access for the recommendations of a session (BR9–BR11) and the coach's decisions.

Reads what the calculation needs (the plan items, the library with its
graphs, the rule templates) in a fixed number of queries whatever the size
of the plan or the library (NFR3: ≤ 3 s), and writes the result. Writes
never commit by themselves: the session service commits once, so the
recommendations are saved in the same transaction as the closed check-in (T2)
or the changed number of participants (T10).
"""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import ColumnElement, delete, exists, func, insert, literal_column, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.models.agent import AgentNote, AgentRun
from app.models.library import BodyArea, Exercise, ExerciseJoint, ExerciseMuscle, ExerciseRelation, Rule
from app.models.plan import Plan, v_plan_item
from app.models.recommendation import (
    Recommendation,
    RecommendationDecision,
    RecommendationFactor,
    v_session_plan,
)
from app.repositories.plan_repository import PLAN_CHECK_RULES, load_check_items
from app.schemas.session import RecommendationSet
from app.services.plan_check import RELAXATION_FAMILY, CheckItem
from app.services.recommendation_engine import (
    LOAD_LEVELS,
    RULE_ALTERNATIVE,
    RULE_REPLACEMENT,
    RULE_WARNING,
    Edge,
    RecExercise,
    RecItem,
)
from app.services.recommendation_engine import Recommendation as EngineRecommendation

SIDES = ("both", "left", "right")


@dataclass(frozen=True)
class EngineInput:
    items: list[RecItem]
    target_duration_min: int | None
    exercises: dict[int, RecExercise]
    edges: list[Edge]
    templates: dict[int, str]


@dataclass(frozen=True)
class FactorRow:
    factor: str
    body_area_id: int | None
    body_area_name: str | None
    count: int


@dataclass(frozen=True)
class RecommendationRow:
    id: int
    rule_id: int
    form: str
    is_warning: bool
    plan_item_id: int
    pair_plan_item_id: int | None
    phase: str
    side: str
    seq: int
    exercise_id: int
    exercise_name: str
    exercise_is_symmetric: bool
    reps_count: int
    pair_reps_count: int | None
    candidate_id: int | None
    candidate_name: str | None
    candidate_is_symmetric: bool | None
    candidate_reps_count: int | None
    pair_candidate_reps_count: int | None
    affected_count: int
    explanation: str
    explanation_source: str
    decision: str | None
    factors: list[FactorRow]


@dataclass(frozen=True)
class DecisionState:
    recommendation_id: int
    decision: str | None
    set: RecommendationSet = RecommendationSet.RULES


@dataclass(frozen=True)
class AgentAnswerRow:
    wish: str | None
    wish_answer: str | None
    notes: list[str]


class RecommendationRepository(Protocol):
    async def agent_answer(self, session_id: int) -> AgentAnswerRow | None: ...
    async def plan_items(self, plan_id: int) -> list[RecItem]: ...
    async def target_duration(self, plan_id: int) -> int | None: ...
    async def engine_input(self, plan_id: int) -> EngineInput: ...
    async def insert(
        self,
        session_id: int,
        recommendations: list[EngineRecommendation],
        agent_run_id: int | None = None,
    ) -> None: ...
    async def delete_for_session(self, session_id: int, only: RecommendationSet | None = None) -> None: ...
    async def list_for_session(
        self, session_id: int, which: RecommendationSet = RecommendationSet.RULES
    ) -> list[RecommendationRow]: ...
    async def decision_state(self, session_id: int, recommendation_id: int) -> DecisionState | None: ...
    async def insert_decision(self, recommendation_id: int, decision: str) -> bool: ...
    async def delete_decision(self, recommendation_id: int) -> None: ...
    async def has_decisions(self, session_id: int, only: RecommendationSet | None = None) -> bool: ...
    async def undecided_count(self, session_id: int, which: RecommendationSet) -> int: ...
    async def plan_check_items(self, plan_id: int) -> list[CheckItem]: ...
    async def session_check_items(self, session_id: int) -> list[CheckItem]: ...
    async def check_templates(self) -> dict[int, str]: ...


def _in_set(which: RecommendationSet) -> ColumnElement[bool]:
    """The recommendations of one set: those of the AI set belong to a run of the agent."""
    run_id = Recommendation.agent_run_id
    return run_id.is_not(None) if which == RecommendationSet.AI else run_id.is_(None)


def _rec_exercise(ex: Exercise, units: dict[str, int]) -> RecExercise:
    area_loads: dict[int, int] = {}
    for j in ex.joints:
        area = j.joint.body_area_id
        area_loads[area] = max(area_loads.get(area, 0), LOAD_LEVELS[j.load_level])
    main_areas = {j.joint.body_area_id for j in ex.joints if j.is_primary} | {
        m.muscle.body_area_id for m in ex.muscles if m.is_primary
    }
    all_areas = {j.joint.body_area_id for j in ex.joints} | {m.muscle.body_area_id for m in ex.muscles}
    return RecExercise(
        id=ex.id,
        name=ex.name,
        mode=ex.mode,
        difficulty=ex.difficulty,
        starting_pose=ex.starting_pose,
        is_symmetric=ex.is_symmetric,
        is_active=ex.is_active,
        area_loads=area_loads,
        main_muscles=tuple(
            m.muscle_id for m in sorted((m for m in ex.muscles if m.is_primary), key=lambda m: m.target_order)
        ),
        main_areas=frozenset(main_areas),
        all_areas=frozenset(all_areas),
        families=frozenset(f.id for f in ex.families),
        compensations=frozenset(c.id for c in ex.compensations),
        is_relaxation=any(f.name.lower() == RELAXATION_FAMILY for f in ex.families),
        unit_sec=units,
    )


class SqlAlchemyRecommendationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def plan_items(self, plan_id: int) -> list[RecItem]:
        result = await self._session.execute(
            select(v_plan_item).where(v_plan_item.c.plan_id == plan_id).order_by(v_plan_item.c.seq)
        )
        return [RecItem(r.plan_item_id, r.seq, r.phase, r.side, r.reps_count, r.exercise_id) for r in result]

    async def target_duration(self, plan_id: int) -> int | None:
        return await self._session.scalar(select(Plan.target_duration_min).where(Plan.id == plan_id))

    async def engine_input(self, plan_id: int) -> EngineInput:
        """The plan, the whole library (about 100 exercises; inactive ones are never candidates),
        the progression edges and the templates of rules 9–11."""
        items = await self.plan_items(plan_id)
        target = await self.target_duration(plan_id)
        # duration of one repetition by side: item_duration_sec() is the only implementation
        units = [
            func.kinetune.item_duration_sec(
                1, Exercise.rep_duration_sec, Exercise.is_symmetric, literal_column(f"'{s}'::kinetune.side")
            ).label(s)
            for s in SIDES
        ]
        result = await self._session.execute(
            select(Exercise, *units).options(
                selectinload(Exercise.joints).joinedload(ExerciseJoint.joint),
                selectinload(Exercise.muscles).joinedload(ExerciseMuscle.muscle),
                selectinload(Exercise.compensations),
                selectinload(Exercise.families),
            )
        )
        exercises = {
            row.Exercise.id: _rec_exercise(row.Exercise, {s: getattr(row, s) for s in SIDES})
            for row in result
        }
        edges = [
            Edge(r.from_exercise_id, r.to_exercise_id, r.is_manual)
            for r in await self._session.scalars(
                select(ExerciseRelation).where(ExerciseRelation.type == "progression")
            )
        ]
        rules = await self._session.execute(
            select(Rule.id, Rule.explanation).where(
                Rule.id.in_((RULE_ALTERNATIVE, RULE_REPLACEMENT, RULE_WARNING))
            )
        )
        return EngineInput(items, target, exercises, edges, {rule_id: text for rule_id, text in rules})

    async def insert(
        self,
        session_id: int,
        recommendations: list[EngineRecommendation],
        agent_run_id: int | None = None,
    ) -> None:
        """The Rules set, or with a run of the agent the AI set (its texts are the agent's own)."""
        for rec in recommendations:
            rec_id = await self._session.scalar(
                insert(Recommendation)
                .values(
                    session_id=session_id,
                    plan_item_id=rec.plan_item_id,
                    pair_plan_item_id=rec.pair_plan_item_id,
                    rule_id=rec.rule_id,
                    form=rec.form,
                    is_warning=rec.candidate_id is None,
                    candidate_exercise_id=rec.candidate_id,
                    candidate_reps_count=rec.reps,
                    pair_candidate_reps_count=rec.pair_reps,
                    affected_count=rec.affected_count,
                    explanation=rec.explanation,
                    explanation_source="template" if agent_run_id is None else "llm",
                    agent_run_id=agent_run_id,
                )
                .returning(Recommendation.id)
            )
            await self._session.execute(
                insert(RecommendationFactor),
                [
                    {
                        "recommendation_id": rec_id,
                        "factor": f.kind,
                        "body_area_id": f.body_area_id,
                        "affected_count": f.count,
                    }
                    for f in rec.factors
                ],
            )

    async def delete_for_session(self, session_id: int, only: RecommendationSet | None = None) -> None:
        """Both sets or one. Factors and decisions cascade; the database allows it only while the
        session is closed."""
        stmt = delete(Recommendation).where(Recommendation.session_id == session_id)
        await self._session.execute(stmt if only is None else stmt.where(_in_set(only)))

    async def list_for_session(
        self, session_id: int, which: RecommendationSet = RecommendationSet.RULES
    ) -> list[RecommendationRow]:
        """In class order (the place's first item), with the names and the decision."""
        item, pair = v_plan_item.alias("item"), v_plan_item.alias("pair")
        original, candidate = aliased(Exercise), aliased(Exercise)
        result = await self._session.execute(
            select(
                Recommendation,
                item.c.phase,
                item.c.side,
                item.c.seq,
                item.c.reps_count,
                pair.c.reps_count.label("pair_reps_count"),
                original.id.label("exercise_id"),
                original.name.label("exercise_name"),
                original.is_symmetric.label("exercise_is_symmetric"),
                candidate.name.label("candidate_name"),
                candidate.is_symmetric.label("candidate_is_symmetric"),
                RecommendationDecision.decision,
            )
            .join(item, item.c.plan_item_id == Recommendation.plan_item_id)
            .outerjoin(pair, pair.c.plan_item_id == Recommendation.pair_plan_item_id)
            .join(original, original.id == item.c.exercise_id)
            .outerjoin(candidate, candidate.id == Recommendation.candidate_exercise_id)
            .outerjoin(RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id)
            .where(Recommendation.session_id == session_id, _in_set(which))
            .order_by(item.c.seq)
        )
        rows = result.all()
        factors: dict[int, list[FactorRow]] = {}
        found = await self._session.execute(
            select(RecommendationFactor, BodyArea.name_en)
            .join(Recommendation, Recommendation.id == RecommendationFactor.recommendation_id)
            .outerjoin(BodyArea, BodyArea.id == RecommendationFactor.body_area_id)
            .where(Recommendation.session_id == session_id, _in_set(which))
            .order_by(RecommendationFactor.affected_count.desc(), RecommendationFactor.id)
        )
        for f, area_name in found:
            factors.setdefault(f.recommendation_id, []).append(
                FactorRow(f.factor, f.body_area_id, area_name, f.affected_count)
            )
        return [
            RecommendationRow(
                id=r.Recommendation.id,
                rule_id=r.Recommendation.rule_id,
                form=r.Recommendation.form,
                is_warning=r.Recommendation.is_warning,
                plan_item_id=r.Recommendation.plan_item_id,
                pair_plan_item_id=r.Recommendation.pair_plan_item_id,
                phase=r.phase,
                side=r.side,
                seq=r.seq,
                exercise_id=r.exercise_id,
                exercise_name=r.exercise_name,
                exercise_is_symmetric=r.exercise_is_symmetric,
                reps_count=r.reps_count,
                pair_reps_count=r.pair_reps_count,
                candidate_id=r.Recommendation.candidate_exercise_id,
                candidate_name=r.candidate_name,
                candidate_is_symmetric=r.candidate_is_symmetric,
                candidate_reps_count=r.Recommendation.candidate_reps_count,
                pair_candidate_reps_count=r.Recommendation.pair_candidate_reps_count,
                affected_count=r.Recommendation.affected_count,
                explanation=r.Recommendation.explanation,
                explanation_source=r.Recommendation.explanation_source,
                decision=r.decision,
                factors=factors.get(r.Recommendation.id, []),
            )
            for r in rows
        ]

    async def agent_answer(self, session_id: int) -> AgentAnswerRow | None:
        """The wish and the notes of the run that wrote the AI set of the session (None: no AI set)."""
        run = await self._session.scalar(
            select(AgentRun).where(
                AgentRun.id.in_(
                    select(Recommendation.agent_run_id).where(
                        Recommendation.session_id == session_id, _in_set(RecommendationSet.AI)
                    )
                )
            )
        )
        if run is None:
            return None
        notes = await self._session.scalars(
            select(AgentNote.note).where(AgentNote.agent_run_id == run.id).order_by(AgentNote.position)
        )
        return AgentAnswerRow(run.wish, run.wish_answer, list(notes))

    # ---- decisions (T4, Undo) ----

    async def decision_state(self, session_id: int, recommendation_id: int) -> DecisionState | None:
        """None for a recommendation of another session: its existence is not revealed."""
        row = (
            await self._session.execute(
                select(Recommendation.id, Recommendation.agent_run_id, RecommendationDecision.decision)
                .outerjoin(
                    RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id
                )
                .where(Recommendation.id == recommendation_id, Recommendation.session_id == session_id)
            )
        ).first()
        if row is None:
            return None
        which = RecommendationSet.RULES if row.agent_run_id is None else RecommendationSet.AI
        return DecisionState(row.id, row.decision, which)

    async def insert_decision(self, recommendation_id: int, decision: str) -> bool:
        """False when a decision exists already (the primary key keeps one, also for two clicks)."""
        inserted = await self._session.scalar(
            pg_insert(RecommendationDecision)
            .values(recommendation_id=recommendation_id, decision=decision)
            .on_conflict_do_nothing(index_elements=[RecommendationDecision.recommendation_id])
            .returning(RecommendationDecision.recommendation_id)
        )
        return inserted is not None

    async def delete_decision(self, recommendation_id: int) -> None:
        """Undo; the database allows it only while the session is closed (DQ41)."""
        await self._session.execute(
            delete(RecommendationDecision).where(
                RecommendationDecision.recommendation_id == recommendation_id
            )
        )

    async def has_decisions(self, session_id: int, only: RecommendationSet | None = None) -> bool:
        decided = (
            exists()
            .where(RecommendationDecision.recommendation_id == Recommendation.id)
            .where(Recommendation.session_id == session_id)
        )
        return bool(
            await self._session.scalar(select(decided if only is None else decided.where(_in_set(only))))
        )

    async def undecided_count(self, session_id: int, which: RecommendationSet) -> int:
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Recommendation)
                .outerjoin(
                    RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id
                )
                .where(
                    Recommendation.session_id == session_id,
                    _in_set(which),
                    RecommendationDecision.recommendation_id.is_(None),
                )
            )
            or 0
        )

    # ---- the session check before "Finish preparation" ----

    async def plan_check_items(self, plan_id: int) -> list[CheckItem]:
        return await load_check_items(self._session, v_plan_item, v_plan_item.c.plan_id == plan_id)

    async def session_check_items(self, session_id: int) -> list[CheckItem]:
        return await load_check_items(
            self._session, v_session_plan, v_session_plan.c.session_id == session_id
        )

    async def check_templates(self) -> dict[int, str]:
        result = await self._session.execute(
            select(Rule.id, Rule.explanation).where(Rule.id.in_(PLAN_CHECK_RULES))
        )
        return {rule_id: text for rule_id, text in result}
