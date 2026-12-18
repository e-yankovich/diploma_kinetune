"""Data access for the recommendations of a session (BR9–BR11).

Reads what the calculation needs (the plan items, the library with its
graphs, the rule templates) in a fixed number of queries whatever the size
of the plan or the library (NFR3: ≤ 3 s), and writes the result. Writes
never commit by themselves: the session service commits once, so the
recommendations are saved in the same transaction as the closed check-in (T2)
or the changed number of participants (T10).
"""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import delete, func, insert, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.models.library import BodyArea, Exercise, ExerciseJoint, ExerciseMuscle, ExerciseRelation, Rule
from app.models.plan import Plan, v_plan_item
from app.models.recommendation import (
    Recommendation,
    RecommendationDecision,
    RecommendationFactor,
)
from app.services.plan_check import RELAXATION_FAMILY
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
    reps_count: int
    pair_reps_count: int | None
    candidate_id: int | None
    candidate_name: str | None
    candidate_reps_count: int | None
    pair_candidate_reps_count: int | None
    affected_count: int
    explanation: str
    explanation_source: str
    decision: str | None
    factors: list[FactorRow]


class RecommendationRepository(Protocol):
    async def plan_items(self, plan_id: int) -> list[RecItem]: ...
    async def engine_input(self, plan_id: int) -> EngineInput: ...
    async def insert(self, session_id: int, recommendations: list[EngineRecommendation]) -> None: ...
    async def delete_for_session(self, session_id: int) -> None: ...
    async def list_for_session(self, session_id: int) -> list[RecommendationRow]: ...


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
        main_muscles=frozenset(m.muscle_id for m in ex.muscles if m.is_primary),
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

    async def engine_input(self, plan_id: int) -> EngineInput:
        """The plan, the whole library (about 100 exercises; inactive ones are never candidates),
        the progression edges and the templates of rules 9–11."""
        items = await self.plan_items(plan_id)
        target = await self._session.scalar(select(Plan.target_duration_min).where(Plan.id == plan_id))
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

    async def insert(self, session_id: int, recommendations: list[EngineRecommendation]) -> None:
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
                    explanation_source="template",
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

    async def delete_for_session(self, session_id: int) -> None:
        """Factors and decisions cascade; the database allows it only while the session is closed."""
        await self._session.execute(delete(Recommendation).where(Recommendation.session_id == session_id))

    async def list_for_session(self, session_id: int) -> list[RecommendationRow]:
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
                candidate.name.label("candidate_name"),
                RecommendationDecision.decision,
            )
            .join(item, item.c.plan_item_id == Recommendation.plan_item_id)
            .outerjoin(pair, pair.c.plan_item_id == Recommendation.pair_plan_item_id)
            .join(original, original.id == item.c.exercise_id)
            .outerjoin(candidate, candidate.id == Recommendation.candidate_exercise_id)
            .outerjoin(RecommendationDecision, RecommendationDecision.recommendation_id == Recommendation.id)
            .where(Recommendation.session_id == session_id)
            .order_by(item.c.seq)
        )
        rows = result.all()
        factors: dict[int, list[FactorRow]] = {}
        found = await self._session.execute(
            select(RecommendationFactor, BodyArea.name_en)
            .join(Recommendation, Recommendation.id == RecommendationFactor.recommendation_id)
            .outerjoin(BodyArea, BodyArea.id == RecommendationFactor.body_area_id)
            .where(Recommendation.session_id == session_id)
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
                reps_count=r.reps_count,
                pair_reps_count=r.pair_reps_count,
                candidate_id=r.Recommendation.candidate_exercise_id,
                candidate_name=r.candidate_name,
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
