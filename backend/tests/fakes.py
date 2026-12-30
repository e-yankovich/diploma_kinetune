"""Test doubles: in-memory objects shaped like the ORM models and a fake repository."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.repositories.account_repository import AccountRow, Coach, LoginAccount
from app.repositories.agent_repository import RunJob, RunRow
from app.repositories.checkin_repository import FormBodyArea, TokenSession
from app.repositories.exercise_repository import BodyAreaRow, ExerciseFilter, FamilyCount
from app.repositories.group_repository import (
    AcceptedRow,
    GroupAreaRow,
    GroupRow,
    GroupSessionRow,
    GroupTotalsRow,
    RecentFactorsRow,
)
from app.repositories.plan_repository import (
    ExerciseFlags,
    ItemRef,
    LockedPlan,
    PlanFilter,
    PlanItemRow,
    PlanRow,
)
from app.repositories.recommendation_repository import (
    AgentAnswerRow,
    DecisionState,
    EngineInput,
    FactorRow,
    RecommendationRow,
)
from app.repositories.session_repository import (
    ClassItemRow,
    DiscomfortRow,
    LockedSession,
    PlanState,
    SessionRow,
    SummaryRow,
)
from app.schemas.pagination import PageParams
from app.schemas.session import RecommendationSet, SessionScope
from app.services.plan_check import CheckExercise, CheckItem
from app.services.recommendation_service import RecommendationService
from app.services.session_service import SessionService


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
        muscles=[
            SimpleNamespace(muscle=SimpleNamespace(name=m), is_primary=p, target_order=n if p else None)
            for n, (m, p) in enumerate(muscles, start=1)
        ],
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

# the explanation templates BR1–BR8 of the rule table (db/03_reference_data.sql);
# test_plan_builder_db.py checks that the database holds the same texts
RULE_TEMPLATES = {
    1: "The plan needs a warm-up, a main part and a cool-down, in this order: {problem}.",
    2: '"{exercise}" is {mode} and is placed in the warm-up; the warm-up contains only dynamic exercises.',
    3: '"{exercise}" is a high-difficulty exercise placed in the {phase}.',
    4: "No dynamic exercise for the same joint, muscle or body part comes before the static exercise "
    '"{exercise}".',
    5: "Static exercises make up {share}% of the main part (limit 65%).",
    6: '"{exercise}" needs a compensating exercise later in the class, but none follows. Options: {options}.',
    7: '"{exercise}" is planned only for the {side} side in the {phase}.',
    8: "The plan lasts {plan_minutes} min; the target is {target_minutes} min (allowed difference: 5 min).",
}

COACH = Coach(
    id=2,
    display_name="Laura (demo coach)",
    email="laura@kinetune.test",
    password_changed_at=datetime(2026, 12, 1, 9, 0, 0, 500_000, tzinfo=UTC),
)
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
    """Plans by coach id, with the database rules the service relies on.

    Like the triggers: a written plan or item moves the plan back to draft and
    changes updated_at; commit() checks that positions are 1..n in each phase
    (the deferred UNIQUE constraint). Filtering and sorting are covered by the
    database tests.
    """

    plans: dict[int, list[PlanRow]] = field(default_factory=dict)
    items: dict[int, list[PlanItemRow]] = field(default_factory=dict)
    exercises: dict[int, SimpleNamespace] = field(default_factory=dict)
    last_filter: PlanFilter | None = None
    last_page: PageParams | None = None
    commits: int = 0
    writes: int = 0  # rows written since the last commit

    # ---- reading ----

    def _with_totals(self, row: PlanRow) -> PlanRow:
        if row.id not in self.items:
            return row
        own = self.items[row.id]
        return replace(row, item_count=len(own), duration_sec=sum(i.duration_sec for i in own))

    async def list_plans(self, coach_id: int, flt: PlanFilter, page: PageParams) -> tuple[list, int]:
        self.last_filter, self.last_page = flt, page
        own = [self._with_totals(p) for p in self.plans.get(coach_id, [])]
        return own[page.offset : page.offset + page.limit], len(own)

    async def get_plan(self, coach_id: int, plan_id: int) -> PlanRow | None:
        row = next((p for p in self.plans.get(coach_id, []) if p.id == plan_id), None)
        return self._with_totals(row) if row else None

    async def list_items(self, plan_id: int) -> list[PlanItemRow]:
        phase_order = ["warm_up", "main", "cool_down"]
        return sorted(self.items.get(plan_id, []), key=lambda i: (phase_order.index(i.phase), i.position))

    # ---- writes ----

    def _owner(self, plan_id: int) -> int:
        return next(c for c, rows in self.plans.items() if any(p.id == plan_id for p in rows))

    def _touch(self, plan_id: int, **values) -> None:
        """A change of the plan or an item: draft again, new updated_at."""
        coach_id = self._owner(plan_id)
        rows = self.plans[coach_id]
        i = next(n for n, p in enumerate(rows) if p.id == plan_id)
        rows[i] = replace(
            rows[i], **values, status="draft", updated_at=rows[i].updated_at + timedelta(seconds=1)
        )
        self.writes += 1

    def _plan_of_item(self, item_id: int) -> int:
        return next(pid for pid, own in self.items.items() if any(i.id == item_id for i in own))

    async def lock_plan(self, coach_id: int, plan_id: int) -> LockedPlan | None:
        row = await self.get_plan(coach_id, plan_id)
        return LockedPlan(row.id, row.status, row.updated_at, row.is_locked) if row else None

    async def create_plan(self, coach_id: int, values: dict) -> int:
        plan_id = 1 + max((p.id for rows in self.plans.values() for p in rows), default=0)
        self.plans.setdefault(coach_id, []).append(make_plan_row(plan_id, **values))
        self.items[plan_id] = []
        self.writes += 1
        return plan_id

    async def update_plan(self, plan_id: int, values: dict) -> None:
        if set(values) != {"status"}:
            self._touch(plan_id, **values)
            return
        # a status change alone: one step forward only, like the trigger fn_plan_status
        row = await self.get_plan(self._owner(plan_id), plan_id)
        steps = {("draft", "completed"), ("completed", "reviewed")}
        assert (row.status, values["status"]) in steps, f"{row.status} -> {values['status']}"
        rows = self.plans[self._owner(plan_id)]
        i = next(n for n, p in enumerate(rows) if p.id == plan_id)
        rows[i] = replace(
            rows[i], status=values["status"], updated_at=rows[i].updated_at + timedelta(seconds=1)
        )
        self.writes += 1

    async def list_item_refs(self, plan_id: int) -> list[ItemRef]:
        return [
            ItemRef(i.id, i.exercise.id, i.phase, i.position, i.side, i.reps_count)
            for i in await self.list_items(plan_id)
        ]

    @staticmethod
    def _duration(exercise, side: str, reps: int) -> int:
        return reps * exercise.rep_duration_sec  # alternating: the total of both sides

    async def insert_item(self, plan_id, exercise_id, phase, position, side, reps_count) -> int:
        item_id = 1 + max((i.id for own in self.items.values() for i in own), default=0)
        exercise = self.exercises[exercise_id]
        self.items.setdefault(plan_id, []).append(
            PlanItemRow(
                item_id,
                phase,
                position,
                side,
                reps_count,
                self._duration(exercise, side, reps_count),
                exercise,
            )
        )
        self._touch(plan_id)
        return item_id

    async def update_item(self, item_id: int, values: dict) -> None:
        plan_id = self._plan_of_item(item_id)
        own = self.items[plan_id]
        i = next(n for n, item in enumerate(own) if item.id == item_id)
        item = replace(own[i], **values)
        own[i] = replace(item, duration_sec=self._duration(item.exercise, item.side, item.reps_count))
        self._touch(plan_id)

    async def delete_item(self, item_id: int) -> None:
        plan_id = self._plan_of_item(item_id)
        self.items[plan_id] = [i for i in self.items[plan_id] if i.id != item_id]
        self._touch(plan_id)

    async def get_exercise_flags(self, exercise_id: int) -> ExerciseFlags | None:
        ex = self.exercises.get(exercise_id)
        return ExerciseFlags(ex.id, ex.is_active, ex.is_symmetric) if ex else None

    async def duplicate_plan(self, plan_id: int, title: str | None) -> int:
        coach_id = self._owner(plan_id)
        source = await self.get_plan(coach_id, plan_id)
        copy_id = await self.create_plan(
            coach_id,
            {
                "title": title or f"{source.title} (copy)",
                "notes": source.notes,
                "target_duration_min": source.target_duration_min,
            },
        )
        for item in await self.list_items(plan_id):
            await self.insert_item(
                copy_id, item.exercise.id, item.phase, item.position, item.side, item.reps_count
            )
        return copy_id

    async def list_check_items(self, plan_id: int) -> list[CheckItem]:
        """Every fake exercise belongs to body area 1 (main), so BR4 only looks at the mode."""
        return [
            CheckItem(
                id=item.id,
                seq=seq,
                phase=item.phase,
                side=item.side,
                duration_sec=item.duration_sec,
                exercise=CheckExercise(
                    id=item.exercise.id,
                    name=item.exercise.name,
                    mode=item.exercise.mode,
                    difficulty=item.exercise.difficulty,
                    is_symmetric=item.exercise.is_symmetric,
                    main_areas=frozenset({1}),
                    all_areas=frozenset({1}),
                    compensations=tuple((c.id, c.name) for c in item.exercise.compensations),
                ),
            )
            for seq, item in enumerate(await self.list_items(plan_id), start=1)
        ]

    async def rule_templates(self) -> dict[int, str]:
        return dict(RULE_TEMPLATES)

    async def commit(self) -> None:
        for own in self.items.values():
            for phase in ("warm_up", "main", "cool_down"):
                positions = sorted(i.position for i in own if i.phase == phase)
                assert positions == list(range(1, len(positions) + 1)), f"{phase}: {positions}"
        self.commits += 1
        self.writes = 0


@dataclass
class FakeAccountRepository:
    """Active coach accounts only, like the real repository. password_hashes: by coach id."""

    coaches: dict[int, Coach] = field(default_factory=lambda: {COACH.id: COACH})
    password_hashes: dict[int, str] = field(default_factory=dict)
    inactive: dict[int, Coach] = field(default_factory=dict)
    logins: list[int] = field(default_factory=list)
    commits: int = 0

    async def get_active_coach(self, user_id: int) -> Coach | None:
        return self.coaches.get(user_id)

    async def find_login(self, email: str) -> LoginAccount | None:
        for coach in self.coaches.values():
            if coach.email == email and coach.id in self.password_hashes:
                return LoginAccount(id=coach.id, password_hash=self.password_hashes[coach.id])
        return None

    async def record_login(self, user_id: int) -> None:
        self.logins.append(user_id)

    async def get_password_hash(self, user_id: int) -> str | None:
        return self.password_hashes.get(user_id)

    async def set_password_hash(self, user_id: int, password_hash: str) -> None:
        # like the trigger trg_app_user_password_changed
        self.password_hashes[user_id] = password_hash
        changed = datetime.now(UTC)
        if user_id in self.coaches:
            self.coaches[user_id] = replace(self.coaches[user_id], password_changed_at=changed)
        if user_id in self.inactive:
            self.inactive[user_id] = replace(self.inactive[user_id], password_changed_at=changed)

    async def set_display_name(self, user_id: int, display_name: str) -> None:
        self.coaches[user_id] = replace(self.coaches[user_id], display_name=display_name)

    async def set_active(self, user_id: int, active: bool) -> None:
        if active and user_id in self.inactive:
            self.coaches[user_id] = self.inactive.pop(user_id)
        elif not active and user_id in self.coaches:
            self.inactive[user_id] = self.coaches.pop(user_id)

    def _row(self, coach: Coach, active: bool) -> AccountRow:
        return AccountRow(coach.id, coach.email, coach.display_name, active, ("coach",))

    async def find_account(self, email: str) -> AccountRow | None:
        return next((a for a in await self.list_accounts() if a.email == email), None)

    async def list_accounts(self) -> list[AccountRow]:
        rows = [self._row(c, True) for c in self.coaches.values()]
        rows += [self._row(c, False) for c in self.inactive.values()]
        return sorted(rows, key=lambda a: a.id)

    async def create_coach(self, email: str, display_name: str, password_hash: str) -> int:
        new_id = max([*self.coaches, *self.inactive, 0]) + 1
        self.coaches[new_id] = Coach(new_id, display_name, email, datetime.now(UTC))
        self.password_hashes[new_id] = password_hash
        return new_id

    async def commit(self) -> None:
        self.commits += 1


def demo_plans() -> FakePlanRepository:
    """Two plans of the demo coach (a locked one with items, a draft) and one of another coach."""
    half_split = make_exercise(7, "Half Split Hamstring Stretch – Static", mode="static", difficulty=2)
    half_split.is_symmetric = False
    neck = make_exercise(3, "Neck Circles – Dynamic")
    cobra = make_exercise(5, "Cobra Stretch – Static", mode="static")
    retired = make_exercise(9, "Old Exercise", active=False)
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
            COACH.id: [
                locked,
                make_plan_row(4, "Shoulders (work in progress)"),
                make_plan_row(6, "Ankles and calves", status="reviewed", target_duration_min=8),
            ],
            3: [make_plan_row(8, "Evening relaxation", status="reviewed", target_duration_min=20)],
        },
        items={
            1: [
                PlanItemRow(101, "warm_up", 1, "both", 20, 60, neck),
                PlanItemRow(107, "main", 1, "left", 6, 24, half_split),
                PlanItemRow(108, "main", 2, "right", 6, 24, half_split),
            ],
            4: [],
            6: [
                PlanItemRow(601, "warm_up", 1, "both", 20, 80, neck),
                PlanItemRow(602, "main", 1, "both", 4, 16, cobra),
                PlanItemRow(603, "main", 2, "both", 6, 24, cobra),
            ],
        },
        exercises={e.id: e for e in (neck, half_split, cobra, retired)},
    )


# ---------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------

# a fixed "now" for the session tests: Tue, 15 Dec 2026, 12:00 in Vilnius
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
TOKEN = "t" * 43


def make_session_row(id: int, starts_at: datetime, **fields) -> SessionRow:
    duration = fields.pop("plan_duration_sec", 2700)
    values = {
        "group_name": "Tuesday evening",
        "status": "open",
        "checkin_token": TOKEN,
        "checkin_closed_at": None,
        "participants_present": None,
        "created_at": T0,
        "checkin_count": 0,
        "plan_id": 1,
        "plan_title": "Hips and hamstrings",
        "plan_status": "reviewed",
        "plan_is_locked": False,
        "plan_item_count": 16,
    }
    values.update(fields)
    return SessionRow(
        id=id,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(seconds=duration),
        plan_duration_sec=duration,
        **values,
    )


@dataclass
class FakeSessionRepository:
    """Sessions of the demo coach; plans by id with their status.

    Scope, ordering and the views are covered by the database tests; the fake
    keeps the rows the service reads and records what it writes.
    """

    sessions: dict[int, SessionRow] = field(default_factory=dict)
    plan_status: dict[int, str] = field(default_factory=dict)
    groups: list[str] = field(default_factory=list)
    summary: SummaryRow | None = None
    discomfort: list[DiscomfortRow] = field(default_factory=list)
    created: list[dict] = field(default_factory=list)
    updates: list[tuple[int, dict]] = field(default_factory=list)
    deleted: list[int] = field(default_factory=list)
    commits: int = 0
    rollbacks: int = 0
    used_set: dict[int, str] = field(default_factory=dict)  # session.recommendation_set
    last_scope: SessionScope | None = None
    class_items: dict[int, list[ClassItemRow]] = field(default_factory=dict)
    completed: list[int] = field(default_factory=list)

    def _own(self, coach_id: int, session_id: int) -> SessionRow | None:
        return self.sessions.get(session_id) if coach_id == COACH.id else None

    async def list_sessions(self, coach_id, scope, page):
        self.last_scope = scope
        rows = list(self.sessions.values()) if coach_id == COACH.id else []
        return rows[page.offset : page.offset + page.limit], len(rows)

    async def get_session(self, coach_id, session_id):
        return self._own(coach_id, session_id)

    async def lock_session(self, coach_id, session_id):
        row = self._own(coach_id, session_id)
        if row is None:
            return None
        return LockedSession(
            row.id, row.status, row.starts_at, row.plan_id, row.checkin_count, row.participants_present
        )

    async def get_plan_state(self, coach_id, plan_id):
        if coach_id != COACH.id or plan_id not in self.plan_status:
            return None
        return PlanState(plan_id, self.plan_status[plan_id])

    async def create_session(self, coach_id, values):
        self.created.append(values)
        new_id = max(self.sessions, default=0) + 1
        self.sessions[new_id] = make_session_row(
            new_id,
            values["starts_at"],
            group_name=values["group_name"],
            plan_id=values["plan_id"],
            checkin_token=values["checkin_token"],
        )
        return new_id

    async def update_session(self, session_id, values):
        self.updates.append((session_id, values))
        row = {k: v for k, v in values.items() if k != "recommendation_set"}
        if row != values:
            self.used_set[session_id] = values["recommendation_set"]
        self.sessions[session_id] = replace(self.sessions[session_id], **row)

    async def delete_session(self, session_id):
        self.deleted.append(session_id)
        del self.sessions[session_id]

    async def group_names(self, coach_id, q):
        return [g for g in self.groups if not q or q.lower() in g.lower()]

    async def checkin_count(self, coach_id, session_id):
        row = self._own(coach_id, session_id)
        return (row.checkin_count, row.status) if row else None

    async def checkin_summary(self, session_id):
        return self.summary, self.discomfort

    async def class_plan(self, session_id):
        return self.class_items.get(session_id, [])

    async def complete_ended(self, coach_id, ended_before):
        ended = [
            r
            for r in self.sessions.values()
            if coach_id == COACH.id and r.status == "reviewed" and r.ends_at < ended_before
        ]
        for r in ended:
            self.sessions[r.id] = replace(r, status="done")
        self.completed.extend(r.id for r in ended)
        return len(ended)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def demo_sessions() -> FakeSessionRepository:
    """Session 1 today 19:00 with 4 check-ins; session 2 next week, none; plans 1 ready, 5 draft."""
    today = make_session_row(1, datetime(2026, 12, 15, 17, 0, tzinfo=UTC), checkin_count=4)
    later = make_session_row(2, datetime(2026, 12, 22, 17, 0, tzinfo=UTC), group_name="Morning group")
    return FakeSessionRepository(
        sessions={1: today, 2: later},
        plan_status={1: "reviewed", 3: "reviewed", 5: "draft"},
        groups=["Tuesday evening", "Morning group"],
        summary=SummaryRow("closed", 3, 4, 4, True, 1, 2),
        discomfort=[DiscomfortRow(1, "lower_back", "Lower back", 2), DiscomfortRow(5, "knee", "Knee", 0)],
    )


@dataclass
class FakeRecommendationRepository:
    """The input of the calculation and the saved recommendations of the sessions.

    The calculation itself is covered by test_recommendation_engine.py, the
    queries by the database tests; the fake records what the service writes.
    """

    data: EngineInput = field(default_factory=lambda: EngineInput([], None, {}, [], {}))
    rows: dict[int, list[RecommendationRow]] = field(default_factory=dict)
    inserted: list[tuple[int, list]] = field(default_factory=list)
    ai_rows: dict[int, list[RecommendationRow]] = field(default_factory=dict)  # the AI set
    ai_inserted: list[tuple[int, list, int]] = field(default_factory=list)
    answer: AgentAnswerRow = field(default_factory=lambda: AgentAnswerRow(None, None, []))
    deleted: list[int] = field(default_factory=list)
    decisions: dict[int, str] = field(default_factory=dict)
    plan_check: list[CheckItem] = field(default_factory=list)  # the plan (v_plan_item)
    session_check: list[CheckItem] = field(default_factory=list)  # the session plan (v_session_plan)

    async def plan_items(self, plan_id):
        return self.data.items

    async def engine_input(self, plan_id):
        return self.data

    def _sets(self, only):
        sets = {RecommendationSet.RULES: self.rows, RecommendationSet.AI: self.ai_rows}
        return list(sets.values()) if only is None else [sets[only]]

    async def insert(self, session_id, recommendations, agent_run_id=None):
        if agent_run_id is not None:
            self.ai_inserted.append((session_id, recommendations, agent_run_id))
        else:
            self.inserted.append((session_id, recommendations))

    async def delete_for_session(self, session_id, only=None):
        if only is None:
            self.deleted.append(session_id)
        for rows in self._sets(only):
            for r in rows.pop(session_id, []):
                self.decisions.pop(r.id, None)

    async def list_for_session(self, session_id, which=RecommendationSet.RULES):
        (rows,) = self._sets(which)
        return [replace(r, decision=self.decisions.get(r.id)) for r in rows.get(session_id, [])]

    async def agent_answer(self, session_id):
        return self.answer if self.ai_rows.get(session_id) else None

    async def target_duration(self, plan_id):
        return self.data.target_duration_min

    async def decision_state(self, session_id, recommendation_id):
        for which in RecommendationSet:
            (rows,) = self._sets(which)
            if any(r.id == recommendation_id for r in rows.get(session_id, [])):
                return DecisionState(recommendation_id, self.decisions.get(recommendation_id), which)
        return None

    async def insert_decision(self, recommendation_id, decision):
        if recommendation_id in self.decisions:
            return False
        self.decisions[recommendation_id] = str(decision)
        return True

    async def delete_decision(self, recommendation_id):
        self.decisions.pop(recommendation_id, None)

    async def has_decisions(self, session_id, only=None):
        return any(r.id in self.decisions for rows in self._sets(only) for r in rows.get(session_id, []))

    async def undecided_count(self, session_id, which):
        (rows,) = self._sets(which)
        return sum(r.id not in self.decisions for r in rows.get(session_id, []))

    async def plan_check_items(self, plan_id):
        return self.plan_check

    async def session_check_items(self, session_id):
        return self.session_check

    async def check_templates(self):
        return RULE_TEMPLATES


def card(id: int, item_id: int, *, rule_id: int = 10) -> RecommendationRow:
    """A saved recommendation of session 1 (rule 10 replacement, 11 warning), undecided."""
    return RecommendationRow(
        id=id,
        rule_id=rule_id,
        form="replacement",
        is_warning=rule_id == 11,
        plan_item_id=item_id,
        pair_plan_item_id=None,
        phase="main",
        side="both",
        seq=item_id,
        exercise_id=1,
        exercise_name="Forward bend",
        exercise_is_symmetric=True,
        reps_count=10,
        pair_reps_count=None,
        candidate_id=None if rule_id == 11 else 2,
        candidate_name=None if rule_id == 11 else "Seated bend",
        candidate_is_symmetric=None if rule_id == 11 else True,
        candidate_reps_count=None if rule_id == 11 else 10,
        pair_candidate_reps_count=None,
        affected_count=2,
        explanation="text",
        explanation_source="template",
        decision=None,
        factors=[FactorRow("discomfort", 1, "Lower back", 2)],
    )


def recommendation_service(sessions, recommendations=None):
    recs = recommendations if recommendations is not None else FakeRecommendationRepository()
    return RecommendationService(recs, sessions)


def session_service(sessions, recommendations=None, clock=lambda: NOW):
    """The session service on fakes, with the recommendations on the same session repository."""
    recs = recommendations if recommendations is not None else FakeRecommendationRepository()
    return SessionService(sessions, RecommendationService(recs, sessions), clock=clock)


# ---------------------------------------------------------------------
# Group history
# ---------------------------------------------------------------------


@dataclass
class FakeGroupRepository:
    """Fixed rows of one group; the grouping by name is covered by the database tests."""

    group_totals: GroupTotalsRow = field(default_factory=lambda: GroupTotalsRow(None, 0, None, 0, 0))
    recent: RecentFactorsRow = field(default_factory=lambda: RecentFactorsRow(0, 0, 0, []))
    rows: list[GroupSessionRow] = field(default_factory=list)
    asked_name: str | None = None
    asked_classes: int | None = None

    async def list_groups(self, coach_id, now, page):
        rows = [GroupRow("Tuesday evening", 2, datetime(2026, 12, 8, 17, 0, tzinfo=UTC), None)]
        return rows[page.offset : page.offset + page.limit], len(rows)

    async def totals(self, coach_id, group_name):
        self.asked_name = group_name
        return self.group_totals

    async def recent_factors(self, coach_id, group_name, classes):
        self.asked_classes = classes
        return self.recent

    async def list_sessions(self, coach_id, group_name, page):
        return self.rows[page.offset : page.offset + page.limit], len(self.rows)


def demo_groups() -> FakeGroupRepository:
    return FakeGroupRepository(
        group_totals=GroupTotalsRow("Tuesday evening", 2, 7.0, checkin_total=12, base_total=14),
        recent=RecentFactorsRow(2, 0, 2, [GroupAreaRow(9, "knee", "Knee", 1)]),
        rows=[
            GroupSessionRow(
                id=1,
                starts_at=datetime(2026, 12, 1, 17, 0, tzinfo=UTC),
                plan_id=1,
                plan_title="Hips and hamstrings",
                participants_present=8,
                checkin_count=6,
                base_count=8,
                low_energy_count=0,
                poor_sleep_count=1,
                areas=[GroupAreaRow(9, "knee", "Knee", 4)],
                accepted=[AcceptedRow("replacement", False, "Half-Kneeling", "Standing")],
            )
        ],
    )


# ---------------------------------------------------------------------
# The public check-in form
# ---------------------------------------------------------------------

OPEN_TOKEN = "o" * 43
COACH_NAME = "Laura (demo coach)"
T_CLASS = datetime(2026, 12, 15, 17, 0, tzinfo=UTC)
CLOSED_TOKEN = "c" * 43
FULL_TOKEN = "f" * 43
FORM_AREAS = [
    FormBodyArea(6, "lower_back", "Lower back", "Поясница"),
    FormBodyArea(9, "knee", "Knee", "Колено"),
]


@dataclass
class FakeCheckinRepository:
    """Three sessions by token: open (2 answers), closed, and open with the maximum of answers."""

    sessions: dict[str, TokenSession] = field(
        default_factory=lambda: {
            OPEN_TOKEN: TokenSession(1, "open", COACH_NAME, T_CLASS, 2),
            CLOSED_TOKEN: TokenSession(2, "closed", COACH_NAME, T_CLASS - timedelta(hours=9), 5),
            FULL_TOKEN: TokenSession(3, "open", COACH_NAME, T_CLASS + timedelta(hours=2), 30),
        }
    )
    added: list[tuple[int, dict, list[int]]] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)
    commits: int = 0

    async def find_session(self, token, *, lock=False):
        if lock:
            self.locked.append(token)
        return self.sessions.get(token)

    async def form_body_areas(self):
        return FORM_AREAS

    async def add_checkin(self, session_id, values, body_area_ids):
        self.added.append((session_id, values, body_area_ids))

    async def commit(self):
        self.commits += 1


# ---------------------------------------------------------------------
# The recommendation agent
# ---------------------------------------------------------------------


@dataclass
class FakeAgentRepository:
    """The runs of the agent in memory; `sessions` finds the session of a run."""

    sessions: FakeSessionRepository
    runs: dict[int, RunRow] = field(default_factory=dict)
    session_of: dict[int, int] = field(default_factory=dict)
    wish_answers: dict[int, str | None] = field(default_factory=dict)
    notes: dict[int, list[str]] = field(default_factory=dict)

    async def create_run(self, session_id, model, wish):
        run_id = len(self.runs) + 1
        self.runs[run_id] = RunRow(run_id, "running", wish, NOW, None, [])
        self.session_of[run_id] = session_id
        return run_id

    async def latest_run(self, session_id):
        ids = [i for i, s in self.session_of.items() if s == session_id]
        return self.runs[max(ids)] if ids else None

    async def job(self, run_id):
        session_id = self.session_of.get(run_id)
        if session_id not in self.sessions.sessions or self.runs[run_id].status != "running":
            return None
        plan_id = self.sessions.sessions[session_id].plan_id
        return RunJob(COACH.id, session_id, plan_id, self.runs[run_id].wish)

    async def add_call(self, run_id, call):
        self.runs[run_id].steps.append((call.tool, call.is_error))

    async def finish_run(self, run_id, status, wish_answer=None):
        if self.runs[run_id].status != "running":
            return False
        self.runs[run_id] = replace(self.runs[run_id], status=str(status), finished_at=NOW)
        self.wish_answers[run_id] = wish_answer
        return True

    async def add_notes(self, run_id, notes):
        self.notes[run_id] = notes
