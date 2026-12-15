"""Unit tests of the plan check BR1–BR8 (pure function, no database)."""

import time

import pytest

from app.services.plan_check import CheckExercise, CheckItem, check_plan
from tests.fakes import RULE_TEMPLATES as TEMPLATES

HIP, KNEE, BACK = 1, 2, 3  # body areas


def ex(
    id, name, mode="dynamic", difficulty=1, symmetric=True, main=(HIP,), other=(), comp=(), relaxation=False
):
    return CheckExercise(
        id=id,
        name=name,
        mode=mode,
        difficulty=difficulty,
        is_symmetric=symmetric,
        main_areas=frozenset(main),
        all_areas=frozenset(main) | frozenset(other),
        compensations=tuple(comp),
        is_relaxation=relaxation,
    )


HIP_SWING = ex(1, "Hip Swing")
KNEE_BEND = ex(2, "Knee Bend", main=(KNEE,))
PIGEON = ex(3, "Pigeon – Static", mode="static")
SPLIT = ex(4, "Half Split – Static", mode="static", symmetric=False, main=(KNEE,), other=(HIP,))
FLOW = ex(5, "Hip Flow – Stato-Dynamic", mode="stato_dynamic")
CHILD = ex(6, "Child's Pose", mode="static", main=(BACK,))
BRIDGE = ex(7, "Wheel", difficulty=3, main=(BACK,), comp=((6, "Child's Pose"), (8, "Knees to Chest")))
KNEES = ex(8, "Knees to Chest", main=(BACK,))
CAT = ex(9, "Cat-Cow", main=(BACK,))


def plan(*rows):
    """rows: (phase, exercise) or (phase, exercise, side) in class order; every item lasts 60 s."""
    items = []
    for n, (phase, exercise, *side) in enumerate(rows, start=1):
        items.append(
            CheckItem(
                id=100 + n,
                seq=n,
                phase=phase,
                side=side[0] if side else "both",
                duration_sec=60,
                exercise=exercise,
            )
        )
    return items


def rules(warnings) -> list[int]:
    return [w.rule_id for w in warnings]


GOOD_ROWS = (
    ("warm_up", HIP_SWING),
    ("warm_up", KNEE_BEND),
    ("warm_up", CAT),
    ("main", PIGEON),
    ("main", HIP_SWING),
    ("main", SPLIT, "left"),
    ("main", SPLIT, "right"),
    ("main", KNEE_BEND),
    ("main", BRIDGE),
    ("cool_down", KNEES),
    ("cool_down", CHILD),
)
GOOD = plan(*GOOD_ROWS)


def test_a_plan_that_keeps_every_rule_has_no_warnings():
    assert check_plan(GOOD, target_duration_min=11, templates=TEMPLATES) == []


class TestBR1:
    def test_an_empty_plan_gets_one_warning_only(self):
        [warning] = check_plan([], target_duration_min=45, templates=TEMPLATES)
        assert (warning.rule_id, warning.item_ids) == (1, [])
        assert warning.message.endswith("the plan has no exercises.")

    def test_missing_phases_are_named_and_the_other_rules_still_run(self):
        warnings = check_plan(plan(("main", PIGEON)), None, TEMPLATES)
        assert rules(warnings) == [1, 4, 5]
        assert "the warm-up and cool-down are missing" in warnings[0].message


class TestBR2andBR3:
    @pytest.mark.parametrize("exercise, mode", [(PIGEON, "static"), (FLOW, "stato-dynamic")])
    def test_only_dynamic_exercises_in_the_warm_up(self, exercise, mode):
        warnings = check_plan(plan(("warm_up", exercise), *GOOD_ROWS), 12, TEMPLATES)
        br2 = [w for w in warnings if w.rule_id == 2]
        assert len(br2) == 1 and br2[0].item_ids == [101]
        assert f'"{exercise.name}" is {mode} and is placed in the warm-up' in br2[0].message

    @pytest.mark.parametrize("phase, name", [("warm_up", "warm-up"), ("cool_down", "cool-down")])
    def test_no_high_difficulty_in_warm_up_or_cool_down(self, phase, name):
        hard = ex(20, "Hard Dynamic", difficulty=3)
        rows = ((phase, hard), *GOOD_ROWS) if phase == "warm_up" else (*GOOD_ROWS, (phase, hard))
        [br3] = [w for w in check_plan(plan(*rows), 12, TEMPLATES) if w.rule_id == 3]
        assert br3.message == f'"Hard Dynamic" is a high-difficulty exercise placed in the {name}.'

    def test_high_difficulty_in_the_main_part_is_fine(self):
        assert 3 not in rules(check_plan(GOOD, 11, TEMPLATES))


class TestBR4:
    def test_a_static_exercise_needs_an_earlier_dynamic_one_for_its_body_part(self):
        warnings = check_plan(
            plan(("warm_up", KNEE_BEND), ("main", PIGEON), ("cool_down", KNEES)), None, TEMPLATES
        )
        [br4] = [w for w in warnings if w.rule_id == 4]
        assert br4.item_ids == [102] and '"Pigeon – Static"' in br4.message

    def test_a_secondary_area_of_the_dynamic_exercise_counts(self):
        knee_with_hip = ex(21, "Lunge", main=(KNEE,), other=(HIP,))
        warnings = check_plan(
            plan(("warm_up", knee_with_hip), ("main", PIGEON), ("cool_down", KNEES)), None, TEMPLATES
        )
        assert 4 not in rules(warnings)

    def test_a_secondary_area_of_the_static_exercise_does_not_need_warming(self):
        # SPLIT: main knee, secondary hip; a hip exercise does not warm the knee
        warnings = check_plan(
            plan(("warm_up", HIP_SWING), ("main", SPLIT), ("cool_down", KNEES)), None, TEMPLATES
        )
        assert 4 in rules(warnings)

    def test_earlier_in_the_same_phase_counts_later_does_not(self):
        same_phase = plan(("warm_up", CAT), ("main", HIP_SWING), ("main", PIGEON), ("cool_down", KNEES))
        assert 4 not in rules(check_plan(same_phase, None, TEMPLATES))
        later = plan(("warm_up", CAT), ("main", PIGEON), ("main", HIP_SWING), ("cool_down", KNEES))
        assert 4 in rules(check_plan(later, None, TEMPLATES))

    def test_stato_dynamic_does_not_count_as_dynamic(self):
        warnings = check_plan(
            plan(("warm_up", CAT), ("main", FLOW), ("main", PIGEON), ("cool_down", KNEES)), None, TEMPLATES
        )
        assert 4 in rules(warnings)

    def test_relaxation_exercises_are_not_checked(self):
        rest = ex(22, "Constructive Rest – Static", mode="static", main=(BACK,), relaxation=True)
        twist = ex(23, "Supine Spinal Twist – Static", mode="static", main=(BACK,), relaxation=True)
        stretch = ex(24, "Spinal Flexion – Static", mode="static", main=(BACK,))
        rows = plan(("warm_up", KNEE_BEND), ("main", stretch), ("cool_down", twist), ("cool_down", rest))
        [br4] = [w for w in check_plan(rows, None, TEMPLATES) if w.rule_id == 4]
        assert br4.item_ids == [102]  # only the stretch outside the relaxation family

    def test_a_left_right_pair_gives_one_warning(self):
        warnings = check_plan(
            plan(("warm_up", CAT), ("main", SPLIT, "left"), ("main", SPLIT, "right"), ("cool_down", KNEES)),
            None,
            TEMPLATES,
        )
        [br4] = [w for w in warnings if w.rule_id == 4]
        assert br4.item_ids == [102, 103]


class TestBR5:
    def main_part(self, static: int, dynamic: int):
        rows = [("warm_up", HIP_SWING)]
        rows += [("main", ex(30 + n, f"Static {n}", mode="static")) for n in range(static)]
        rows += [("main", ex(40 + n, f"Dynamic {n}")) for n in range(dynamic)]
        return plan(*rows, ("cool_down", KNEES))

    def test_forty_percent_is_allowed_more_is_not(self):
        assert 5 not in rules(check_plan(self.main_part(static=2, dynamic=3), None, TEMPLATES))
        [br5] = [
            w for w in check_plan(self.main_part(static=3, dynamic=4), None, TEMPLATES) if w.rule_id == 5
        ]
        assert br5.message == "Static exercises make up 43% of the main part (limit 40%)."
        assert len(br5.item_ids) == 3

    def test_a_left_right_pair_counts_as_one_exercise_and_stato_dynamic_is_not_static(self):
        rows = plan(
            ("warm_up", KNEE_BEND),
            ("main", SPLIT, "left"),
            ("main", SPLIT, "right"),
            ("main", FLOW),
            ("main", HIP_SWING),
            ("cool_down", KNEES),
        )
        # 1 static of 3 exercises = 33 %; counting rows it would be 2 of 4 = 50 %
        assert 5 not in rules(check_plan(rows, None, TEMPLATES))


class TestBR6:
    def test_any_one_compensating_exercise_within_five_items_is_enough(self):
        assert 6 not in rules(check_plan(GOOD, 11, TEMPLATES))

    def test_none_follows_lists_the_options(self):
        rows = plan(("warm_up", CAT), ("main", BRIDGE), ("cool_down", CAT))
        [br6] = [w for w in check_plan(rows, None, TEMPLATES) if w.rule_id == 6]
        assert br6.message == (
            '"Wheel" needs a compensating exercise later in the class: none follows. '
            'Options: "Child\'s Pose", "Knees to Chest".'
        )
        assert br6.item_ids == [102]

    def test_a_compensating_exercise_before_it_does_not_count(self):
        rows = plan(("warm_up", KNEES), ("main", BRIDGE), ("cool_down", CAT))
        assert 6 in rules(check_plan(rows, None, TEMPLATES))

    def test_more_than_five_items_later_suggests_moving_it_closer(self):
        filler = [("main", ex(50 + n, f"Filler {n}")) for n in range(5)]
        five_later = plan(("warm_up", CAT), ("main", BRIDGE), *filler[:4], ("cool_down", KNEES))
        assert 6 not in rules(check_plan(five_later, None, TEMPLATES))  # 5 items later: fine
        six_later = plan(("warm_up", CAT), ("main", BRIDGE), *filler, ("cool_down", KNEES))
        [br6] = [w for w in check_plan(six_later, None, TEMPLATES) if w.rule_id == 6]
        assert 'the nearest one, "Knees to Chest", comes 6 exercises later' in br6.message

    def test_a_pair_counts_from_its_second_item(self):
        twisted = ex(
            60, "Twist – Static", mode="static", symmetric=False, main=(BACK,), comp=((8, "Knees to Chest"),)
        )
        filler = [("main", ex(70 + n, f"Filler {n}")) for n in range(4)]
        rows = plan(
            ("warm_up", CAT),
            ("main", twisted, "left"),
            ("main", twisted, "right"),
            *filler,
            ("cool_down", KNEES),
        )
        # from the right item: 5 items later -> fine (from the left item it would be 6)
        assert 6 not in rules(check_plan(rows, None, TEMPLATES))


class TestBR7:
    def test_one_side_only_in_a_phase(self):
        rows = plan(("warm_up", HIP_SWING), ("main", SPLIT, "left"), ("cool_down", SPLIT, "right"))
        br7 = [w for w in check_plan(rows, None, TEMPLATES) if w.rule_id == 7]
        assert [w.message for w in br7] == [
            '"Half Split – Static" is planned only for the left side in the main part.',
            '"Half Split – Static" is planned only for the right side in the cool-down.',
        ]

    def test_both_or_both_sides_or_unequal_counts_are_fine(self):
        for rows in (
            [("main", SPLIT, "both")],
            [("main", SPLIT, "right"), ("main", HIP_SWING), ("main", SPLIT, "left")],
            [("main", SPLIT, "left"), ("main", SPLIT, "left"), ("main", SPLIT, "right")],
            [("main", SPLIT, "left"), ("main", SPLIT, "both")],
        ):
            assert 7 not in rules(check_plan(plan(*rows), None, TEMPLATES))


class TestBR8:
    @pytest.mark.parametrize("target, warned", [(11, False), (16, False), (6, False), (17, True), (5, True)])
    def test_five_minutes_either_way(self, target, warned):
        # GOOD lasts 11 items x 60 s = 11 min
        assert (8 in rules(check_plan(GOOD, target, TEMPLATES))) is warned

    def test_message_and_skipped_without_target(self):
        [br8] = check_plan(GOOD, 45, TEMPLATES)
        assert br8.message == "The plan lasts 11 min; the target is 45 min (allowed difference: 5 min)."
        assert check_plan(GOOD, None, TEMPLATES) == []


def test_us2_2_ac1_static_exercise_in_the_warm_up_is_named():
    """US2.2 AC1: a warning about the warm-up rule names the exercise and explains the issue."""
    warnings = check_plan(plan(("warm_up", PIGEON), *GOOD_ROWS), 12, TEMPLATES)
    assert any(w.rule_id == 2 and "Pigeon – Static" in w.message for w in warnings)


def test_nfr2_twenty_exercises_are_checked_well_within_a_second():
    rows = plan(*(("main", ex(80 + n, f"E{n}", mode="static" if n % 2 else "dynamic")) for n in range(20)))
    start = time.perf_counter()
    for _ in range(100):
        check_plan(rows, 45, TEMPLATES)
    assert (time.perf_counter() - start) / 100 < 0.01  # the database part is timed in test_plan_builder_db.py
