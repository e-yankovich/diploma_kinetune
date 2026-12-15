"""Business logic of training plans (read side; editing comes with the plan builder)."""

from app.core.errors import NotFoundError
from app.repositories.plan_repository import PlanFilter, PlanItemRow, PlanRepository, PlanRow
from app.schemas.pagination import Page, PageParams
from app.schemas.plan import PlanDetail, PlanExercise, PlanItemOut, PlanSummary, display_status


def _summary_fields(row: PlanRow) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "status": row.status,
        "display_status": display_status(row.status, row.is_locked),
        "is_locked": row.is_locked,
        "target_duration_min": row.target_duration_min,
        "duration_sec": row.duration_sec,
        "item_count": row.item_count,
        "used_count": row.used_count,
        "last_used_at": row.last_used_at,
        "updated_at": row.updated_at,
    }


def _item(row: PlanItemRow) -> PlanItemOut:
    ex = row.exercise
    return PlanItemOut(
        id=row.id,
        phase=row.phase,
        position=row.position,
        side=row.side,
        reps_count=row.reps_count,
        duration_sec=row.duration_sec,
        exercise=PlanExercise(
            id=ex.id,
            name=ex.name,
            mode=ex.mode,
            difficulty=ex.difficulty,
            is_symmetric=ex.is_symmetric,
            rep_duration_sec=ex.rep_duration_sec,
            is_active=ex.is_active,
        ),
    )


class PlanService:
    def __init__(self, repository: PlanRepository) -> None:
        self._repo = repository

    async def list_plans(self, coach_id: int, flt: PlanFilter, page: PageParams) -> Page[PlanSummary]:
        rows, total = await self._repo.list_plans(coach_id, flt, page)
        return Page[PlanSummary](
            items=[PlanSummary(**_summary_fields(r)) for r in rows],
            total=total,
            limit=page.limit,
            offset=page.offset,
        )

    async def get_plan(self, coach_id: int, plan_id: int) -> PlanDetail:
        row = await self._repo.get_plan(coach_id, plan_id)
        if row is None:
            # the same answer for a plan of another coach: its existence is not revealed
            raise NotFoundError(f"Plan {plan_id} does not exist")
        items = await self._repo.list_items(plan_id)
        return PlanDetail(
            **_summary_fields(row),
            notes=row.notes,
            created_at=row.created_at,
            items=[_item(i) for i in items],
        )
