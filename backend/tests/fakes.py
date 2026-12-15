"""Test doubles: in-memory objects shaped like the ORM models and a fake repository."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import SimpleNamespace

from app.repositories.account_repository import Coach
from app.repositories.exercise_repository import BodyAreaRow, ExerciseFilter, FamilyCount
from app.repositories.plan_repository import PlanFilter, PlanItemRow, PlanRow
from app.schemas.pagination import PageParams


def make_exercise(
    id: int,
    name: str,
    *,
    difficulty: int = 1,
    mode: str = "dynamic",
    pose: str = "seated",
    families: tuple[str, ...] = (),
    joints: tuple[tuple[str, bool, str], ...] = (),
    muscles: tuple[tuple[str, bool], ...] = (),
    compensations: tuple = (),
    active: bool = True,
    description: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=id,
        name=name,
        description=description,
        mode=mode,
        starting_pose=pose,
        is_symmetric=True,
        difficulty=difficulty,
        rep_duration_sec=4,
        is_active=active,
        families=[SimpleNamespace(name=f) for f in families],
        joints=[
            SimpleNamespace(joint=SimpleNamespace(name=j), is_primary=p, load_level=load)
            for j, p, load in joints
        ],
        muscles=[SimpleNamespace(muscle=SimpleNamespace(name=m), is_primary=p) for m, p in muscles],
        compensations=list(compensations),
    )


@dataclass
class FakeExerciseRepository:
    exercises: dict[int, SimpleNamespace] = field(default_factory=dict)
    variations: dict[int, list] = field(default_factory=dict)
    regressions: dict[int, list] = field(default_factory=dict)
    progressions: dict[int, list] = field(default_factory=dict)
    families: list[FamilyCount] = field(default_factory=list)
    body_areas: list[BodyAreaRow] = field(default_factory=list)
    last_filter: ExerciseFilter | None = None
    last_page: PageParams | None = None

    async def list_exercises(self, flt: ExerciseFilter, page: PageParams) -> tuple[list, int]:
        """No filtering (the database tests cover it); pagination like the real repository."""
        self.last_filter, self.last_page = flt, page
        everything = list(self.exercises.values())
        return everything[page.offset : page.offset + page.limit], len(everything)

    async def get_exercise(self, exercise_id: int):
        return self.exercises.get(exercise_id)

    async def list_variations(self, exercise_id: int) -> list:
        return self.variations.get(exercise_id, [])

    async def list_regressions(self, exercise_id: int) -> list:
        return self.regressions.get(exercise_id, [])

    async def list_progressions(self, exercise_id: int) -> list:
        return self.progressions.get(exercise_id, [])

    async def list_families(self) -> list[FamilyCount]:
        return self.families

    async def list_body_areas(self) -> list[BodyAreaRow]:
        return self.body_areas


def ankle_library() -> FakeExerciseRepository:
    """Small library taken from the real 'ankle mobility' family."""
    standing = make_exercise(
        1,
        "Ankle Circles – Standing",
        pose="balance",
        families=("ankle mobility",),
        joints=(("ankle", True, "medium"),),
        muscles=(("shin", True), ("calves", True), ("sole of foot", False)),
        description="Rotation of the foot, standing on one leg.",
    )
    seated = make_exercise(
        2, "Ankle Circles – Seated", families=("ankle mobility",), joints=(("ankle", True, "low"),)
    )
    flexion = make_exercise(
        4,
        "Ankle Flexion and Extension – Standing",
        pose="standing",
        families=("toe mobility", "ankle mobility"),
        joints=(("foot", False, "medium"), ("ankle", True, "medium")),
    )
    child = make_exercise(90, "Child's Pose – Static", mode="static", families=("relaxation",))
    standing.compensations = [child]
    return FakeExerciseRepository(
        exercises={1: standing, 2: seated, 4: flexion},
        variations={1: [seated, flexion]},
        regressions={1: [seated]},
        progressions={2: [standing]},
        families=[
            FamilyCount(
                1,
                "ankle mobility",
                13,
                (
                    "Ankle Circles – Seated",
                    "Ankle Circles – Standing",
                    "Ankle Flexion and Extension – Seated",
                ),
            ),
            FamilyCount(
                2, "toe mobility", 2, ("Ankle Flexion and Extension – Standing", "Toe Spreads – Seated")
            ),
        ],
        body_areas=[BodyAreaRow(7, "abdomen", "Abdomen", 0), BodyAreaRow(9, "knee", "Knee", 1)],
    )


# ---------------------------------------------------------------------
# Plans and the current coach
# ---------------------------------------------------------------------

COACH = Coach(id=2, display_name="Laura (demo coach)")
T0 = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)


def make_plan_row(id: int, title: str, **fields) -> PlanRow:
    values = {
        "notes": None,
        "status": "draft",
        "target_duration_min": None,
        "created_at": T0,
        "updated_at": T0,
        "is_locked": False,
        "duration_sec": 0,
        "item_count": 0,
        "used_count": 0,
        "last_used_at": None,
    }
    values.update(fields)
    return PlanRow(id=id, title=title, **values)


@dataclass
class FakePlanRepository:
    """Plans by coach id; filtering and sorting are covered by the database tests."""

    plans: dict[int, list[PlanRow]] = field(default_factory=dict)
    items: dict[int, list[PlanItemRow]] = field(default_factory=dict)
    last_filter: PlanFilter | None = None
    last_page: PageParams | None = None

    async def list_plans(self, coach_id: int, flt: PlanFilter, page: PageParams) -> tuple[list, int]:
        self.last_filter, self.last_page = flt, page
        own = self.plans.get(coach_id, [])
        return own[page.offset : page.offset + page.limit], len(own)

    async def get_plan(self, coach_id: int, plan_id: int) -> PlanRow | None:
        return next((p for p in self.plans.get(coach_id, []) if p.id == plan_id), None)

    async def list_items(self, plan_id: int) -> list[PlanItemRow]:
        return self.items.get(plan_id, [])


@dataclass
class FakeAccountRepository:
    coaches: dict[int, Coach] = field(default_factory=lambda: {COACH.id: COACH})

    async def get_active_coach(self, user_id: int) -> Coach | None:
        return self.coaches.get(user_id)


def demo_plans() -> FakePlanRepository:
    """Two plans of the demo coach (a locked one with items, a draft) and one of another coach."""
    half_split = make_exercise(7, "Half Split Hamstring Stretch – Static", mode="static", difficulty=2)
    half_split.is_symmetric = False
    neck = make_exercise(3, "Neck Circles – Dynamic")
    locked = make_plan_row(
        1,
        "Hips and hamstrings",
        status="reviewed",
        target_duration_min=40,
        is_locked=True,
        duration_sec=108,
        item_count=3,
        used_count=2,
        last_used_at=T0,
    )
    return FakePlanRepository(
        plans={
            COACH.id: [locked, make_plan_row(4, "Shoulders (work in progress)")],
            3: [make_plan_row(8, "Evening relaxation", status="reviewed", target_duration_min=20)],
        },
        items={
            1: [
                PlanItemRow(101, "warm_up", 1, "both", 20, 60, neck),
                PlanItemRow(107, "main", 1, "left", 6, 24, half_split),
                PlanItemRow(108, "main", 2, "right", 6, 24, half_split),
            ]
        },
    )
