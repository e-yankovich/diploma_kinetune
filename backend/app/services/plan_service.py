"""Business logic of training plans: reading and the plan builder (US2.1).

Writes follow one pattern: lock the plan row, check ownership, lock and
version, change the data, commit, answer with the whole plan.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.errors import (
    InvalidValueError,
    NotFoundError,
    PlanLockedError,
    PreconditionFailedError,
    TargetDurationMissingError,
)
from app.repositories.plan_repository import (
    ItemRef,
    LockedPlan,
    PlanFilter,
    PlanItemRow,
    PlanRepository,
    PlanRow,
)
from app.schemas.pagination import Page, PageParams
from app.schemas.plan import (
    REPS_MAX,
    Phase,
    PlanCheck,
    PlanCreate,
    PlanDetail,
    PlanExercise,
    PlanFinishResult,
    PlanItemCreate,
    PlanItemOut,
    PlanItemUpdate,
    PlanStatus,
    PlanSummary,
    PlanUpdate,
    PlanWarning,
    Side,
    display_status,
)
from app.services.plan_check import check_plan

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
OPPOSITE = {Side.LEFT: Side.RIGHT, Side.RIGHT: Side.LEFT}


def plan_version(updated_at: datetime) -> str:
    """Version of a plan for optimistic locking (ETag / If-Match): updated_at in microseconds.

    plan.updated_at changes with every change of the plan or its items (database triggers).
    """
    return str((updated_at - _EPOCH) // timedelta(microseconds=1))


# ---------------------------------------------------------------------
# Positions: the service works out the new order of every phase, then
# writes only the items whose phase or position changed. Positions stay
# 1..n in each phase without gaps.
# ---------------------------------------------------------------------


@dataclass(eq=False)  # compared by identity: two new items with the same values stay two
class NewItem:
    exercise_id: int
    side: str
    reps_count: int


Layout = dict[str, list]  # phase -> item ids (int) and NewItem objects in class order


def make_layout(refs: list[ItemRef]) -> Layout:
    layout: Layout = {phase.value: [] for phase in Phase}
    for ref in sorted(refs, key=lambda r: r.position):
        layout[ref.phase].append(ref.id)
    return layout


def insert_index(sequence: list, position: int | None) -> int:
    """Index for a 1-based position; None = at the end. A gap after the end is refused."""
    if position is None:
        return len(sequence)
    if position > len(sequence) + 1:
        raise InvalidValueError("body.position", f"Position must be between 1 and {len(sequence) + 1}")
    return position - 1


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

    # ---- reading ----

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
            version=plan_version(row.updated_at),
            items=[_item(i) for i in items],
        )

    # ---- the plan builder ----

    async def create_plan(self, coach_id: int, data: PlanCreate) -> PlanDetail:
        plan_id = await self._repo.create_plan(coach_id, data.model_dump())
        await self._repo.commit()
        return await self.get_plan(coach_id, plan_id)

    async def update_plan(
        self, coach_id: int, plan_id: int, data: PlanUpdate, version: str | None
    ) -> PlanDetail:
        await self._writable(coach_id, plan_id, version)
        await self._repo.update_plan(plan_id, data.model_dump(include=data.model_fields_set))
        await self._repo.commit()
        return await self.get_plan(coach_id, plan_id)

    async def add_item(
        self, coach_id: int, plan_id: int, data: PlanItemCreate, version: str | None
    ) -> PlanDetail:
        await self._writable(coach_id, plan_id, version)
        await self._check_exercise(data.exercise_id, data.side, data.reps_count)
        refs = await self._repo.list_item_refs(plan_id)
        layout = make_layout(refs)
        sequence = layout[data.phase]
        index = insert_index(sequence, data.position)
        sequence.insert(index, NewItem(data.exercise_id, data.side, data.reps_count))
        if data.side != Side.BOTH:
            # paired sides (decided 10 Dec 2026): the other side right after it, same reps
            sequence.insert(index + 1, NewItem(data.exercise_id, OPPOSITE[data.side], data.reps_count))
        await self._write_layout(plan_id, layout, refs)
        await self._repo.commit()
        return await self.get_plan(coach_id, plan_id)

    async def update_item(
        self, coach_id: int, plan_id: int, item_id: int, data: PlanItemUpdate, version: str | None
    ) -> PlanDetail:
        await self._writable(coach_id, plan_id, version)
        refs = await self._repo.list_item_refs(plan_id)
        item = self._find(refs, plan_id, item_id)
        changes = data.model_fields_set
        # only real changes are written: any written item moves the plan back to draft
        values: dict = {}
        if "reps_count" in changes and data.reps_count != item.reps_count:
            values["reps_count"] = data.reps_count
        mirror = None
        if "side" in changes and data.side != item.side:
            values["side"] = data.side
            if "reps_count" not in changes:
                # alternating counts both sides together, left and right count their own side
                if item.side == Side.BOTH:
                    values["reps_count"] = max(1, item.reps_count // 2)
                elif data.side == Side.BOTH:
                    values["reps_count"] = min(item.reps_count * 2, REPS_MAX)
            if item.side == Side.BOTH:
                # both -> left adds the right side after it (and the other way round);
                # left -> both or left -> right does not touch any other item
                mirror = NewItem(
                    item.exercise_id, OPPOSITE[data.side], values.get("reps_count", item.reps_count)
                )
        if values:
            await self._check_exercise(
                item.exercise_id,
                values.get("side", item.side),
                values.get("reps_count", item.reps_count),
                active_only="side" in values,
            )
        layout = make_layout(refs)
        if {"phase", "position"} & changes or mirror:
            layout[item.phase].remove(item.id)
            target = layout[data.phase or item.phase]
            index = (
                insert_index(target, data.position)
                if {"phase", "position"} & changes
                else item.position - 1  # only the mirror: the item keeps its place
            )
            target.insert(index, item.id)
            if mirror:
                target.insert(index + 1, mirror)
        if values:
            await self._repo.update_item(item.id, values)
        await self._write_layout(plan_id, layout, refs)
        await self._repo.commit()
        return await self.get_plan(coach_id, plan_id)

    async def delete_item(self, coach_id: int, plan_id: int, item_id: int, version: str | None) -> PlanDetail:
        await self._writable(coach_id, plan_id, version)
        refs = await self._repo.list_item_refs(plan_id)
        item = self._find(refs, plan_id, item_id)
        layout = make_layout(refs)
        layout[item.phase].remove(item.id)
        await self._repo.delete_item(item.id)
        # the pair item of a left/right pair stays: the two items are independent
        await self._write_layout(plan_id, layout, refs)
        await self._repo.commit()
        return await self.get_plan(coach_id, plan_id)

    async def copy_plan(self, coach_id: int, plan_id: int, title: str | None) -> PlanDetail:
        """Any plan of the coach can be copied, locked ones in particular (T9)."""
        if await self._repo.get_plan(coach_id, plan_id) is None:
            raise NotFoundError(f"Plan {plan_id} does not exist")
        copy_id = await self._repo.duplicate_plan(plan_id, title)
        await self._repo.commit()
        return await self.get_plan(coach_id, copy_id)

    # ---- plan check (BR1–BR8) and finishing ----

    async def _warnings(self, plan_id: int, target_duration_min: int | None) -> list[PlanWarning]:
        items = await self._repo.list_check_items(plan_id)
        templates = await self._repo.rule_templates()
        return [
            PlanWarning(rule_id=w.rule_id, message=w.message, item_ids=w.item_ids)
            for w in check_plan(items, target_duration_min, templates)
        ]

    async def check_plan(self, coach_id: int, plan_id: int) -> PlanCheck:
        """Read only: the warnings of the current plan; the builder shows them after every change."""
        row = await self._repo.get_plan(coach_id, plan_id)
        if row is None:
            raise NotFoundError(f"Plan {plan_id} does not exist")
        return PlanCheck(
            plan_id=plan_id,
            version=plan_version(row.updated_at),
            warnings=await self._warnings(plan_id, row.target_duration_min),
        )

    async def finish_plan(
        self, coach_id: int, plan_id: int, confirm_warnings: bool, version: str | None
    ) -> PlanFinishResult:
        """Finish: draft -> completed -> reviewed (Ready).

        No warnings: reviewed at once. Warnings: the plan stays completed (UI Draft)
        until the coach confirms them ("Finish anyway"). A plan only moves forward here;
        any later change moves it back to draft (database trigger).
        """
        await self._writable(coach_id, plan_id, version)
        row = await self._repo.get_plan(coach_id, plan_id)
        if row.target_duration_min is None:
            raise TargetDurationMissingError(plan_id)
        warnings = await self._warnings(plan_id, row.target_duration_min)
        target = PlanStatus.REVIEWED if not warnings or confirm_warnings else PlanStatus.COMPLETED
        order = [PlanStatus.DRAFT, PlanStatus.COMPLETED, PlanStatus.REVIEWED]
        # the trigger allows only one step at a time: draft -> completed -> reviewed
        for step in order[order.index(PlanStatus(row.status)) + 1 : order.index(target) + 1]:
            await self._repo.update_plan(plan_id, {"status": step.value})
        await self._repo.commit()
        return PlanFinishResult(plan=await self.get_plan(coach_id, plan_id), warnings=warnings)

    # ---- helpers ----

    async def _writable(self, coach_id: int, plan_id: int, version: str | None) -> LockedPlan:
        plan = await self._repo.lock_plan(coach_id, plan_id)
        if plan is None:
            raise NotFoundError(f"Plan {plan_id} does not exist")
        if plan.is_locked:
            raise PlanLockedError(plan_id)
        if version is not None and version != plan_version(plan.updated_at):
            raise PreconditionFailedError(f"Plan {plan_id} was changed by another request; reload it")
        return plan

    async def _check_exercise(
        self, exercise_id: int, side: str, reps: int, *, active_only: bool = True
    ) -> None:
        ex = await self._repo.get_exercise_flags(exercise_id)
        if ex is None:
            raise InvalidValueError("body.exercise_id", f"Exercise {exercise_id} does not exist")
        if active_only and not ex.is_active:
            raise InvalidValueError("body.exercise_id", f"Exercise {exercise_id} is not active")
        if ex.is_symmetric and side != Side.BOTH:
            raise InvalidValueError("body.side", f"Exercise {exercise_id} is symmetric: side must be both")
        if not ex.is_symmetric and side == Side.BOTH and reps % 2:
            raise InvalidValueError(
                "body.reps_count", "Alternating sides need an even number of repetitions: half for each side"
            )

    @staticmethod
    def _find(refs: list[ItemRef], plan_id: int, item_id: int) -> ItemRef:
        item = next((r for r in refs if r.id == item_id), None)
        if item is None:
            raise NotFoundError(f"Item {item_id} does not exist in plan {plan_id}")
        return item

    async def _write_layout(self, plan_id: int, layout: Layout, refs: list[ItemRef]) -> None:
        """Insert the new items and move the others to their new phase and position."""
        current = {r.id: (r.phase, r.position) for r in refs}
        for phase, sequence in layout.items():
            for position, entry in enumerate(sequence, start=1):
                if isinstance(entry, NewItem):
                    await self._repo.insert_item(
                        plan_id, entry.exercise_id, phase, position, entry.side, entry.reps_count
                    )
                elif current[entry] != (phase, position):
                    await self._repo.update_item(entry, {"phase": phase, "position": position})
