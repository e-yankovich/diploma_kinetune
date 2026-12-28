"""Unit tests of PlanService and the display status (no database)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import (
    InvalidValueError,
    NotFoundError,
    PlanLockedError,
    PreconditionFailedError,
    TargetDurationMissingError,
)
from app.repositories.plan_repository import PlanFilter
from app.schemas.pagination import PageParams
from app.schemas.plan import (
    PlanCreate,
    PlanDisplayStatus,
    PlanItemCreate,
    PlanItemUpdate,
    PlanUpdate,
    display_status,
)
from app.services.plan_service import PlanService, insert_index, plan_version
from tests.fakes import COACH, demo_plans


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "status, is_locked, expected",
    [
        ("draft", False, PlanDisplayStatus.DRAFT),
        ("completed", False, PlanDisplayStatus.DRAFT),  # warnings not confirmed yet
        ("reviewed", False, PlanDisplayStatus.READY),
        ("reviewed", True, PlanDisplayStatus.LOCKED),
        ("draft", True, PlanDisplayStatus.LOCKED),  # cannot happen in the database; locked wins
    ],
)
def test_display_status(status, is_locked, expected):
    assert display_status(status, is_locked) == expected


class TestPlanService:
    def test_list_returns_only_the_coach_plans_as_a_page(self):
        service = PlanService(demo_plans())
        page = run(service.list_plans(COACH.id, PlanFilter(), PageParams(limit=1)))
        assert (page.total, page.limit, page.offset) == (3, 1, 0)
        [plan] = page.items
        assert (plan.id, plan.display_status, plan.is_locked, plan.used_count) == (
            1,
            PlanDisplayStatus.LOCKED,
            True,
            2,
        )

    def test_get_plan_returns_the_items_in_class_order(self):
        plan = run(PlanService(demo_plans()).get_plan(COACH.id, 1))
        assert [i.id for i in plan.items] == [101, 107, 108]
        pair = plan.items[1:]
        assert [i.side for i in pair] == ["left", "right"]
        assert pair[0].exercise.is_symmetric is False and pair[0].exercise.mode == "static"
        assert plan.duration_sec == sum(i.duration_sec for i in plan.items)

    def test_plan_without_items(self):
        plan = run(PlanService(demo_plans()).get_plan(COACH.id, 4))
        assert plan.items == [] and plan.display_status == PlanDisplayStatus.DRAFT

    @pytest.mark.parametrize("plan_id", [8, 999])  # another coach's plan, a missing plan
    def test_plan_of_another_coach_is_not_found(self, plan_id):
        with pytest.raises(NotFoundError, match=f"Plan {plan_id} does not exist"):
            run(PlanService(demo_plans()).get_plan(COACH.id, plan_id))


# ---------------------------------------------------------------------
# The plan builder (US2.1): positions, paired sides, lock, version
# ---------------------------------------------------------------------


def layout(plan) -> list[tuple]:
    return [(i.phase, i.position, i.exercise.id, i.side, i.reps_count) for i in plan.items]


class TestLayoutHelpers:
    def test_insert_index(self):
        assert insert_index(["a", "b"], None) == 2
        assert insert_index(["a", "b"], 1) == 0 and insert_index(["a", "b"], 3) == 2
        with pytest.raises(InvalidValueError) as error:
            insert_index(["a", "b"], 4)
        assert error.value.details == [
            {"location": "body.position", "message": "Position must be between 1 and 3"}
        ]

    def test_plan_version_is_microseconds_and_changes_with_updated_at(self):
        t = datetime(2026, 12, 15, 10, 0, 0, 123456, tzinfo=UTC)
        assert plan_version(t) == "1797328800123456"
        assert plan_version(t + timedelta(microseconds=1)) != plan_version(t)


class TestPlanBuilder:
    def setup_method(self):
        self.repo = demo_plans()
        self.service = PlanService(self.repo)

    def test_create_plan_starts_as_an_empty_draft(self):
        plan = run(self.service.create_plan(COACH.id, PlanCreate(title="  New plan ")))
        assert (plan.title, plan.status, plan.items, plan.target_duration_min) == (
            "New plan",
            "draft",
            [],
            None,
        )
        assert self.repo.commits == 1

    def test_add_at_the_end_and_in_the_middle(self):
        plan = run(
            self.service.add_item(
                COACH.id, 6, PlanItemCreate(exercise_id=3, phase="main", reps_count=10), None
            )
        )
        assert layout(plan)[-1] == ("main", 3, 3, "both", 10)
        plan = run(
            self.service.add_item(
                COACH.id, 6, PlanItemCreate(exercise_id=3, phase="main", position=1, reps_count=8), None
            )
        )
        assert [(p, pos, ex) for p, pos, ex, _, _ in layout(plan) if p == "main"] == [
            ("main", 1, 3),
            ("main", 2, 5),
            ("main", 3, 5),
            ("main", 4, 3),
        ]

    def test_a_change_moves_a_ready_plan_back_to_draft_and_recalculates_the_duration(self):
        before = run(self.service.get_plan(COACH.id, 6))
        plan = run(
            self.service.add_item(
                COACH.id, 6, PlanItemCreate(exercise_id=3, phase="cool_down", reps_count=5), None
            )
        )
        assert (before.status, plan.status) == ("reviewed", "draft")
        assert plan.duration_sec == before.duration_sec + 5 * 4  # US2.1 AC1: the total is recalculated
        assert plan.version != before.version

    @pytest.mark.parametrize("side, pair", [("left", ["left", "right"]), ("right", ["right", "left"])])
    def test_one_side_of_an_asymmetric_exercise_adds_the_other_side_after_it(self, side, pair):
        plan = run(
            self.service.add_item(
                COACH.id,
                6,
                PlanItemCreate(exercise_id=7, phase="main", position=1, side=side, reps_count=6),
                None,
            )
        )
        main = [i for i in plan.items if i.phase == "main"]
        assert [(i.exercise.id, i.side, i.reps_count, i.position) for i in main[:2]] == [
            (7, pair[0], 6, 1),
            (7, pair[1], 6, 2),
        ]
        assert [i.position for i in main] == [1, 2, 3, 4]

    def test_alternating_sides_are_one_item_with_the_total_repetitions(self):
        plan = run(
            self.service.add_item(
                COACH.id, 4, PlanItemCreate(exercise_id=7, phase="main", reps_count=6), None
            )
        )
        [item] = plan.items
        assert (item.side, item.duration_sec) == ("both", 6 * 4)

    def test_alternating_sides_need_an_even_number(self):
        odd = PlanItemCreate(exercise_id=7, phase="main", reps_count=5)
        with pytest.raises(InvalidValueError) as error:
            run(self.service.add_item(COACH.id, 4, odd, None))
        assert error.value.details[0]["location"] == "body.reps_count"
        plan = run(self.service.add_item(COACH.id, 4, odd.model_copy(update={"reps_count": 6}), None))
        item_id = plan.items[0].id
        with pytest.raises(InvalidValueError):
            run(self.service.update_item(COACH.id, 4, item_id, PlanItemUpdate(reps_count=7), None))
        # one side counts its own repetitions: any number
        run(self.service.update_item(COACH.id, 4, item_id, PlanItemUpdate(side="left", reps_count=7), None))

    def test_changing_the_side_keeps_the_repetitions_of_each_side(self):
        data = PlanItemCreate(exercise_id=7, phase="main", reps_count=10)
        [item] = run(self.service.add_item(COACH.id, 4, data, None)).items
        plan = run(self.service.update_item(COACH.id, 4, item.id, PlanItemUpdate(side="left"), None))
        assert [(i.side, i.reps_count) for i in plan.items] == [("left", 5), ("right", 5)]
        plan = run(self.service.update_item(COACH.id, 4, item.id, PlanItemUpdate(side="both"), None))
        assert [(i.side, i.reps_count) for i in plan.items] == [("both", 10), ("right", 5)]

    @pytest.mark.parametrize(
        "exercise_id, side, location, message",
        [
            (3, "left", "body.side", "Exercise 3 is symmetric: side must be both"),
            (9, "both", "body.exercise_id", "Exercise 9 is not active"),
            (99, "both", "body.exercise_id", "Exercise 99 does not exist"),
        ],
    )
    def test_invalid_exercise_or_side_is_refused(self, exercise_id, side, location, message):
        data = PlanItemCreate(exercise_id=exercise_id, phase="main", side=side, reps_count=6)
        with pytest.raises(InvalidValueError) as error:
            run(self.service.add_item(COACH.id, 4, data, None))
        assert error.value.details == [{"location": location, "message": message}]
        assert self.repo.writes == 0 and self.repo.commits == 0

    def test_position_after_the_end_is_refused(self):
        with pytest.raises(InvalidValueError):
            run(
                self.service.add_item(
                    COACH.id, 6, PlanItemCreate(exercise_id=3, phase="main", position=4, reps_count=5), None
                )
            )

    def test_change_reps(self):
        plan = run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(reps_count=30), None))
        assert plan.items[0].reps_count == 30 and plan.items[0].duration_sec == 30 * 4

    def test_unchanged_values_write_nothing(self):
        plan = run(
            self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(reps_count=20, position=1), None)
        )
        assert plan.status == "reviewed" and self.repo.writes == 0  # a ready plan stays ready

    def test_side_both_to_left_adds_the_right_side_after_it(self):
        run(
            self.service.add_item(
                COACH.id, 4, PlanItemCreate(exercise_id=7, phase="main", reps_count=6), None
            )
        )
        run(
            self.service.add_item(
                COACH.id, 4, PlanItemCreate(exercise_id=3, phase="main", reps_count=10), None
            )
        )
        both = run(self.service.get_plan(COACH.id, 4)).items[0]
        plan = run(
            self.service.update_item(COACH.id, 4, both.id, PlanItemUpdate(side="left", reps_count=8), None)
        )
        assert [(i.exercise.id, i.side, i.reps_count, i.position) for i in plan.items] == [
            (7, "left", 8, 1),
            (7, "right", 8, 2),
            (3, "both", 10, 3),
        ]

    @pytest.mark.parametrize(
        "new_side, expected", [("both", ["both", "right"]), ("right", ["right", "right"])]
    )
    def test_other_side_changes_touch_no_other_item(self, new_side, expected):
        # plan 1 is locked: change a copy of it (main part: Half Split left, right)
        copy = run(self.service.copy_plan(COACH.id, 1, None))
        left = next(i for i in copy.items if i.side == "left")
        plan = run(self.service.update_item(COACH.id, copy.id, left.id, PlanItemUpdate(side=new_side), None))
        assert [i.side for i in plan.items if i.phase == "main"] == expected  # nothing added or removed

    def test_symmetric_item_cannot_get_one_side(self):
        with pytest.raises(InvalidValueError, match="Invalid request"):
            run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(side="left"), None))

    def test_move_within_a_phase_and_to_another_phase(self):
        plan = run(self.service.update_item(COACH.id, 6, 603, PlanItemUpdate(position=1), None))
        assert [(i.id, i.position) for i in plan.items if i.phase == "main"] == [(603, 1), (602, 2)]
        plan = run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(phase="main", position=2), None))
        assert [i.id for i in plan.items] == [603, 601, 602]
        assert [i.position for i in plan.items] == [1, 2, 3]
        plan = run(self.service.update_item(COACH.id, 6, 603, PlanItemUpdate(phase="cool_down"), None))
        assert [(i.id, i.phase, i.position) for i in plan.items] == [
            (601, "main", 1),
            (602, "main", 2),
            (603, "cool_down", 1),
        ]

    def test_delete_closes_the_gap_and_keeps_the_pair_item(self):
        copy = run(self.service.copy_plan(COACH.id, 1, None))
        left = next(i for i in copy.items if i.side == "left")
        plan = run(self.service.delete_item(COACH.id, copy.id, left.id, None))
        main = [i for i in plan.items if i.phase == "main"]
        assert [(i.side, i.position) for i in main] == [("right", 1)]

    def test_unknown_item_is_not_found(self):
        with pytest.raises(NotFoundError, match="Item 107 does not exist in plan 6"):
            run(self.service.delete_item(COACH.id, 6, 107, None))

    def test_update_plan_fields(self):
        plan = run(
            self.service.update_plan(COACH.id, 4, PlanUpdate(title="Shoulders", target_duration_min=30), None)
        )
        assert (plan.title, plan.target_duration_min, plan.notes) == ("Shoulders", 30, None)
        plan = run(self.service.update_plan(COACH.id, 4, PlanUpdate(target_duration_min=None), None))
        assert plan.target_duration_min is None and plan.title == "Shoulders"

    @pytest.mark.parametrize(
        "action",
        [
            lambda s: s.update_plan(COACH.id, 1, PlanUpdate(title="x"), None),
            lambda s: s.add_item(
                COACH.id, 1, PlanItemCreate(exercise_id=3, phase="main", reps_count=5), None
            ),
            lambda s: s.update_item(COACH.id, 1, 101, PlanItemUpdate(reps_count=5), None),
            lambda s: s.delete_item(COACH.id, 1, 101, None),
        ],
    )
    def test_a_locked_plan_cannot_change(self, action):
        with pytest.raises(PlanLockedError, match="Plan 1 is locked"):
            run(action(self.service))
        assert self.repo.writes == 0

    def test_another_coach_plan_cannot_change_or_be_copied(self):
        with pytest.raises(NotFoundError):
            run(self.service.update_plan(COACH.id, 8, PlanUpdate(title="x"), None))
        with pytest.raises(NotFoundError):
            run(self.service.copy_plan(COACH.id, 8, None))

    def test_stale_version_is_refused_and_the_current_one_accepted(self):
        current = run(self.service.get_plan(COACH.id, 6)).version
        plan = run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(reps_count=25), current))
        with pytest.raises(PreconditionFailedError, match="changed by another request"):
            run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(reps_count=30), current))
        assert run(self.service.update_item(COACH.id, 6, 601, PlanItemUpdate(reps_count=30), plan.version))

    def test_copy_of_a_locked_plan_is_an_editable_draft_with_the_same_items(self):
        source = run(self.service.get_plan(COACH.id, 1))
        copy = run(self.service.copy_plan(COACH.id, 1, None))
        assert (copy.title, copy.status, copy.is_locked) == ("Hips and hamstrings (copy)", "draft", False)
        assert layout(copy) == layout(source) and copy.id != source.id
        named = run(self.service.copy_plan(COACH.id, 1, "Hips v2"))
        assert named.title == "Hips v2"


class TestCheckAndFinish:
    """Fake plan 6: neck circles (warm-up), cobra static twice (main), target 8 min, lasts 2 min."""

    def setup_method(self):
        self.repo = demo_plans()
        self.service = PlanService(self.repo)

    def build_clean_plan(self):
        plan = run(self.service.create_plan(COACH.id, PlanCreate(title="Clean", target_duration_min=3)))
        for phase in ("warm_up", "main", "cool_down"):
            plan = run(
                self.service.add_item(
                    COACH.id, plan.id, PlanItemCreate(exercise_id=3, phase=phase, reps_count=15), None
                )
            )
        return plan

    def test_check_reads_the_warnings_without_changing_the_plan(self):
        check = run(self.service.check_plan(COACH.id, 6))
        assert [w.rule_id for w in check.warnings] == [1, 5, 8]
        assert check.version == run(self.service.get_plan(COACH.id, 6)).version
        assert self.repo.writes == 0 and self.repo.commits == 0

    def test_check_works_on_a_locked_plan(self):
        assert run(self.service.check_plan(COACH.id, 1)).plan_id == 1

    def test_us2_2_ac3_no_issues(self):
        plan = self.build_clean_plan()
        assert run(self.service.check_plan(COACH.id, plan.id)).warnings == []

    def test_finish_without_warnings_makes_the_plan_ready_in_one_step(self):
        plan = self.build_clean_plan()
        result = run(self.service.finish_plan(COACH.id, plan.id, False, plan.version))
        assert (result.plan.status, result.plan.display_status, result.warnings) == ("reviewed", "ready", [])

    def test_finish_with_warnings_waits_for_confirmation(self):
        run(self.service.update_plan(COACH.id, 6, PlanUpdate(notes="edited"), None))  # ready -> draft
        result = run(self.service.finish_plan(COACH.id, 6, False, None))
        assert (result.plan.status, result.plan.display_status) == ("completed", "draft")
        assert [w.rule_id for w in result.warnings] == [1, 5, 8]
        confirmed = run(self.service.finish_plan(COACH.id, 6, True, result.plan.version))
        assert confirmed.plan.status == "reviewed" and len(confirmed.warnings) == 3

    def test_finish_again_on_a_ready_plan_changes_nothing(self):
        result = run(self.service.finish_plan(COACH.id, 6, False, None))
        assert result.plan.status == "reviewed" and self.repo.writes == 0

    def test_finish_needs_a_target_duration(self):
        with pytest.raises(TargetDurationMissingError, match="Set the target duration of plan 4 first"):
            run(self.service.finish_plan(COACH.id, 4, True, None))

    def test_finish_refuses_a_locked_plan_and_a_stale_version(self):
        with pytest.raises(PlanLockedError):
            run(self.service.finish_plan(COACH.id, 1, True, None))
        with pytest.raises(PreconditionFailedError):
            run(self.service.finish_plan(COACH.id, 6, True, "1"))

    def test_another_coach_plan_is_not_found(self):
        with pytest.raises(NotFoundError):
            run(self.service.check_plan(COACH.id, 8))
