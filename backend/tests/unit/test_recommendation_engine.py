"""The recommendations BR9–BR11 as pure functions (no database).

Each test builds a small library around one rule decided on 17 or 29 Dec 2026
(docs/business-rules.md, "Recommendation details").
"""

import pytest

from app.services.recommendation_engine import (
    Counts,
    Edge,
    Fixed,
    RecExercise,
    RecItem,
    factors_text,
    most_of_main_part_affected,
    recommend,
    walk,
)

KNEE, HIPS, BACK = 9, 5, 6
AREAS = {KNEE: "Knee", HIPS: "Pelvis and hips", BACK: "Lower back"}
HAM, QUAD, GLUTE = 1, 2, 3  # muscles
LOADS = {"low": 1, "medium": 2, "high": 3}
TEMPLATES = {
    9: '{factors}. "{candidate}" is offered next to "{exercise}" for those who need it: {reason}.',
    10: '{factors}. Replacing "{exercise}" with "{candidate}" for the whole group is suggested: {reason}.',
    11: 'No suitable substitute for "{exercise}" was found in the library ({factor}). '
    "Consider fewer repetitions, a smaller amplitude or a slower pace.",
}


def ex(
    id: int,
    name: str | None = None,
    *,
    mode: str = "dynamic",
    difficulty: int = 1,
    pose: str = "standing",
    symmetric: bool = True,
    loads: dict[int, str] | None = None,
    muscles: tuple[int, ...] = (HAM,),
    families: tuple[int, ...] = (1,),
    compensations: tuple[int, ...] = (),
    active: bool = True,
    rep: int = 6,
    relaxation: bool = False,
) -> RecExercise:
    areas = frozenset((loads or {}).keys()) | {HIPS}
    return RecExercise(
        id=id,
        name=name or f"Exercise {id}",
        mode=mode,
        difficulty=difficulty,
        starting_pose=pose,
        is_symmetric=symmetric,
        is_active=active,
        area_loads={a: LOADS[level] for a, level in (loads or {}).items()},
        main_muscles=muscles,
        main_areas=areas,
        all_areas=areas,
        families=frozenset(families),
        compensations=frozenset(compensations),
        is_relaxation=relaxation,
        unit_sec={"both": rep, "left": rep, "right": rep},
    )


def item(id: int, exercise_id: int, *, phase: str = "main", side: str = "both", reps: int = 10) -> RecItem:
    return RecItem(id=id, seq=id, phase=phase, side=side, reps=reps, exercise_id=exercise_id)


def counts(base: int = 8, *, knee: int = 0, hips: int = 0, low_energy: int = 0, poor_sleep: int = 0):
    return Counts(
        base=base,
        checkins=base,
        low_energy=low_energy,
        poor_sleep=poor_sleep,
        discomfort={KNEE: knee, HIPS: hips, BACK: 0},
    )


def run(items, exercises, c, *, edges=(), target=None):
    library = {e.id: e for e in exercises}
    return recommend(items, library, list(edges), c, target, TEMPLATES, AREAS)


WARM = ex(90, "Warm-up swing", loads={KNEE: "low", HIPS: "low"})  # prepares the hips (BR4)


class TestTriggers:
    def test_no_checkins_no_recommendations(self):
        lunge = ex(1, loads={KNEE: "high"})
        c = Counts(base=8, checkins=0, low_energy=0, poor_sleep=0, discomfort={})
        assert run([item(1, 1)], [lunge], c) == []

    def test_a_high_load_on_a_reported_part_fires(self):
        lunge = ex(1, "Lunge", loads={KNEE: "high"})
        side = ex(2, "Side lunge", loads={KNEE: "medium"})
        flat = ex(3, "Floor stretch", loads={HIPS: "medium"})
        found = run([item(1, 1)], [lunge, side, flat], counts(knee=1))
        assert [(r.plan_item_id, r.candidate_id, r.rule_id) for r in found] == [(1, 3, 9)]

    def test_a_medium_load_does_not_fire(self):
        side = ex(2, loads={KNEE: "medium"})
        assert run([item(1, 2)], [side, ex(3)], counts(knee=5)) == []

    def test_balance_and_difficulty_3_fire_only_for_energy_and_sleep(self):
        tree = ex(1, pose="balance")
        hard = ex(2, difficulty=3, families=(2,))
        assert run([item(1, 1), item(2, 2)], [tree, hard], counts(knee=3)) == []
        found = run([item(1, 1), item(2, 2)], [tree, hard], counts(poor_sleep=2))
        assert [r.plan_item_id for r in found] == [1, 2]


class TestForm:
    lunge = ex(1, "Lunge", loads={KNEE: "high"})
    flat = ex(3, "Floor stretch", loads={HIPS: "medium"})

    def test_half_of_the_base_and_two_people_replace(self):
        found = run([item(1, 1)], [self.lunge, self.flat], counts(8, knee=4))
        assert (found[0].form, found[0].rule_id) == ("replacement", 10)

    def test_less_than_half_is_an_alternative(self):
        found = run([item(1, 1)], [self.lunge, self.flat], counts(8, knee=3))
        assert (found[0].form, found[0].rule_id) == ("alternative", 9)

    def test_one_person_is_never_a_replacement(self):
        found = run([item(1, 1)], [self.lunge, self.flat], counts(2, knee=1))
        assert found[0].form == "alternative"

    def test_the_strongest_factor_sets_the_form_and_all_factors_are_on_one_card(self):
        hard = ex(1, "Deep lunge", difficulty=3, loads={KNEE: "high"})
        easy = ex(2, "Easy lunge", difficulty=2, loads={KNEE: "low"})
        found = run([item(1, 1)], [hard, easy], counts(8, knee=1, low_energy=5), edges=[Edge(2, 1, False)])
        assert len(found) == 1
        rec = found[0]
        assert rec.form == "replacement" and rec.candidate_id == 2
        assert [(f.kind, f.count) for f in rec.factors] == [("low_energy", 5), ("discomfort", 1)]
        assert rec.affected_count == 5
        assert rec.explanation.startswith(
            "5 of 8 participants (63%) reported low energy, 1 of 8 (13%) discomfort in the knee."
        )


class TestCandidates:
    def test_a_harder_version_is_never_offered(self):
        lunge = ex(1, loads={KNEE: "high"})
        harder = ex(2, difficulty=2, loads={})
        found = run([item(1, 1)], [lunge, harder], counts(knee=4), edges=[Edge(1, 2, False)])
        assert found[0].rule_id == 11 and found[0].candidate_id is None
        assert found[0].explanation.startswith('No suitable substitute for "Exercise 1"')
        assert "(discomfort in the knee)" in found[0].explanation

    def test_only_family_members_and_direct_regressions(self):
        lunge = ex(1, loads={KNEE: "high"})
        stranger = ex(2, families=(7,))
        far = ex(3, families=(7,))  # a regression of a regression: two steps away
        middle = ex(4, families=(1,), muscles=(QUAD,))  # a direct regression, no shared muscle
        edges = [Edge(3, 4, False), Edge(4, 1, False)]
        found = run([item(1, 1)], [lunge, stranger, far, middle], counts(knee=4), edges=edges)
        assert found[0].rule_id == 11

    def test_another_family_only_through_a_manual_edge(self):
        lunge = ex(1, loads={KNEE: "high"})
        auto = ex(2, families=(7,))
        manual = ex(3, families=(8,))
        assert run([item(1, 1)], [lunge, auto], counts(knee=4), edges=[Edge(2, 1, False)])[0].rule_id == 11
        found = run([item(1, 1)], [lunge, manual], counts(knee=4), edges=[Edge(3, 1, True)])
        assert found[0].candidate_id == 3

    def test_no_exercise_of_the_plan_and_no_candidate_twice(self):
        lunge = ex(1, loads={KNEE: "high"})
        squat = ex(2, loads={KNEE: "high"})
        flat = ex(3)
        other = ex(4)
        found = run([item(1, 1), item(2, 2), item(3, 3)], [lunge, squat, flat, other], counts(knee=4))
        assert [r.candidate_id for r in found] == [4, None]

    def test_inactive_and_without_a_shared_main_muscle_never(self):
        lunge = ex(1, loads={KNEE: "high"})
        old = ex(2, active=False)
        quads = ex(3, muscles=(QUAD,))
        assert run([item(1, 1)], [lunge, old, quads], counts(knee=4))[0].rule_id == 11

    def test_never_a_new_factor(self):
        lunge = ex(1, loads={KNEE: "high"})
        hips = ex(2, loads={HIPS: "high"})
        tree = ex(3, pose="balance")
        found = run([item(1, 1)], [lunge, hips, tree], counts(knee=4, hips=1, low_energy=1))
        assert found[0].rule_id == 11


class TestChoice:
    """A little easier with the same goal, not the easiest one (29 Dec 2026)."""

    def test_the_goal_comes_before_everything_else(self):
        dog = ex(1, difficulty=3, loads={KNEE: "high"}, muscles=(HAM, QUAD))
        other = ex(2, "A other goal", difficulty=2, muscles=(QUAD,))
        goal = ex(3, "Z goal", difficulty=1, mode="static", loads={KNEE: "medium"}, muscles=(HAM,))
        found = run([item(9, 90), item(10, 1)], [WARM, dog, other, goal], counts(knee=4))
        assert found[0].candidate_id == 3 and "same target muscle" in found[0].explanation

    def test_the_second_goal_when_nothing_keeps_the_first(self):
        dog = ex(1, loads={KNEE: "high"}, muscles=(HAM, QUAD, GLUTE))
        second, third = ex(2, "Z second", muscles=(QUAD,)), ex(3, "A third", muscles=(GLUTE,))
        found = run([item(1, 1)], [dog, second, third], counts(knee=4))
        assert found[0].candidate_id == 2 and "works another of its main muscles" in found[0].explanation

    def test_medium_before_easy_and_before_hard(self):
        def pick(original: int, *levels: int) -> int | None:
            place = ex(1, difficulty=original, loads={KNEE: "high"})
            others = [ex(10 + n, difficulty=n) for n in levels]
            found = run([item(1, 1)], [place, *others], counts(knee=4))[0]
            return found.candidate_id and found.candidate_id - 10

        assert pick(3, 1, 2, 3) == 2
        assert pick(2, 1, 2, 3) == 2
        assert pick(2, 1, 3) == 1  # easy only when there is no medium one
        assert pick(2, 3) is None  # never a higher difficulty
        assert pick(1, 1, 2) == 1

    def test_a_lower_load_is_enough_but_it_must_be_lower(self):
        lunge = ex(1, difficulty=3, loads={KNEE: "high"})
        medium = ex(2, difficulty=2, loads={KNEE: "medium"})
        unloaded = ex(3, difficulty=1)
        found = run([item(1, 1)], [lunge, medium, unloaded], counts(knee=4))
        assert found[0].candidate_id == 2
        assert "a lower difficulty, a lower load on the knee" in found[0].explanation
        same_load = ex(4, difficulty=2, loads={KNEE: "high"})
        assert run([item(1, 1)], [lunge, same_load], counts(knee=4))[0].rule_id == 11

    def test_no_balance_and_no_difficulty_3_with_energy_or_sleep(self):
        tree = ex(1, pose="balance", difficulty=2)
        other_tree = ex(2, pose="balance")
        assert run([item(1, 1)], [tree, other_tree], counts(low_energy=4))[0].rule_id == 11
        found = run([item(1, 1)], [tree, other_tree, ex(3)], counts(low_energy=4))
        assert found[0].candidate_id == 3 and "no balance needed" in found[0].explanation
        hard, hard_too = ex(4, difficulty=3), ex(5, difficulty=3)
        assert run([item(1, 4)], [hard, hard_too], counts(poor_sleep=4))[0].rule_id == 11
        assert (
            run([item(1, 4)], [hard, hard_too, ex(6, difficulty=2)], counts(poor_sleep=4))[0].candidate_id
            == 6
        )

    def test_every_factor_is_met(self):
        hard = ex(1, difficulty=3, loads={KNEE: "high"})
        still_loaded = ex(2, difficulty=2, loads={KNEE: "high"})
        assert run([item(1, 1)], [hard, still_loaded], counts(knee=1, low_energy=4))[0].rule_id == 11
        found = run([item(1, 1)], [hard, still_loaded, ex(3)], counts(knee=1, low_energy=4))
        assert found[0].candidate_id == 3

    def test_then_mode_shared_muscles_family_pose_load_and_name(self):
        lunge = ex(1, pose="kneeling", loads={KNEE: "high"}, muscles=(HAM, QUAD))
        b = ex(2, "B", loads={KNEE: "low"})
        a = ex(3, "A", loads={KNEE: "low"})
        ladder = [
            a,  # the name
            ex(4, "No load"),
            ex(5, "Pose", pose="kneeling", loads={KNEE: "low"}),
            ex(6, "Muscles", muscles=(HAM, QUAD), loads={KNEE: "low"}),
        ]
        library = [lunge, b]
        for better in ladder:
            library.append(better)
            assert run([item(1, 1)], library, counts(knee=4))[0].candidate_id == better.id
        static = ex(7, "A static", mode="static", muscles=(HAM, QUAD), pose="kneeling")
        found = run([item(9, 90), item(10, 1)], [WARM, *library, static], counts(knee=4))
        assert found[0].candidate_id == 6

    def test_symmetric_for_symmetric_and_one_sided_for_one_sided(self):
        for symmetric in (True, False):
            lunge = ex(1, symmetric=symmetric, loads={KNEE: "high"})
            other = ex(2, "A other", symmetric=not symmetric)
            like = ex(3, "Z like the original", symmetric=symmetric, pose="seated")
            assert run([item(1, 1)], [lunge, other, like], counts(knee=4))[0].candidate_id == 3
            # nothing like it: the other kind is taken
            assert run([item(1, 1)], [lunge, other], counts(knee=4))[0].candidate_id == 2

    def test_static_for_static_only_after_dynamic_work_for_the_same_goal(self):
        hold = ex(1, mode="static", loads={KNEE: "high"}, muscles=(HAM, QUAD))
        dynamic = ex(2, "Z dynamic", muscles=(HAM,))
        static = ex(3, "A static", mode="static", muscles=(HAM,))
        ham = ex(80, muscles=(HAM,), families=(7,))
        quad = ex(81, muscles=(QUAD,), families=(7,))
        ham_static = ex(82, mode="static", muscles=(HAM,), families=(7,))
        library = [hold, dynamic, static, ham, quad, ham_static]

        def pick(*plan, exercises=library):
            return run(list(plan), exercises, counts(knee=4))[-1].candidate_id

        assert pick(item(1, 80), item(2, 1)) == 3
        assert pick(item(1, 80, phase="warm_up"), item(2, 1)) == 3
        # another muscle, a static exercise or a later one does not prepare the goal
        assert pick(item(1, 81), item(2, 1)) == 2
        assert pick(item(1, 81), item(2, 82), item(3, 1)) == 2
        assert pick(item(1, 81), item(2, 1), item(3, 80)) == 2
        # relaxation stays static
        rest = ex(1, mode="static", loads={KNEE: "high"}, relaxation=True)
        rest_static = ex(3, "Z static", mode="static", relaxation=True)
        assert pick(item(1, 81), item(2, 1), exercises=[rest, dynamic, rest_static, quad]) == 3

    def test_without_the_same_pose_the_pose_of_the_exercise_before_it(self):
        lunge = ex(1, pose="kneeling", loads={KNEE: "high"})
        a_prone = ex(2, "A", pose="prone")
        z_seated = ex(3, "Z", pose="seated")
        before = ex(80, pose="seated", families=(7,))
        earlier = ex(81, pose="prone", families=(7,))
        library = [lunge, a_prone, z_seated, before, earlier]

        def pick(*plan, exercises=library):
            return run(list(plan), exercises, counts(knee=4))[-1].candidate_id

        assert pick(item(1, 1)) == 2  # the first exercise of the class: the name decides
        assert pick(item(1, 81), item(2, 80), item(3, 1)) == 3  # only the one right before counts
        assert pick(item(1, 80), item(2, 81), item(3, 1)) == 2
        assert pick(item(1, 80, phase="warm_up"), item(2, 1)) == 3  # also from the phase before
        # the same pose as the original still comes first
        kneeling = ex(4, "Z kneeling", pose="kneeling")
        assert pick(item(1, 80), item(2, 1), exercises=[*library, kneeling]) == 4

    def test_the_pose_before_is_the_planned_one_even_if_a_change_is_proposed_there(self):
        squat = ex(1, pose="seated", loads={KNEE: "high"}, families=(5,))
        squat_easier = ex(2, pose="supine", families=(5,))
        lunge = ex(3, pose="kneeling", loads={KNEE: "high"})
        a_supine, z_seated = ex(4, "A", pose="supine"), ex(5, "Z", pose="seated")
        library = [squat, squat_easier, lunge, a_supine, z_seated]
        found = run([item(1, 1), item(2, 3)], library, counts(knee=4))
        assert [r.candidate_id for r in found] == [2, 5]


class TestPlanRules:
    def test_br2_a_warm_up_candidate_is_dynamic(self):
        lunge = ex(1, loads={KNEE: "high"})
        static = ex(2, mode="static")
        stato = ex(3, mode="stato_dynamic")
        assert run([item(1, 1, phase="warm_up")], [lunge, static, stato], counts(knee=4))[0].rule_id == 11

    def test_br3_no_difficulty_3_in_warm_up_and_cool_down(self):
        lunge = ex(1, loads={KNEE: "high"}, difficulty=2)
        hard = ex(2, difficulty=3)
        assert run([item(1, 1, phase="cool_down")], [lunge, hard], counts(knee=4))[0].rule_id == 11

    def test_br4_a_static_candidate_needs_a_dynamic_place_before_it(self):
        lunge = ex(1, loads={KNEE: "high"})
        static = ex(2, mode="static")
        # an alternative (one person): BR5 does not count, only BR4 decides
        assert run([item(1, 1)], [lunge, static], counts(knee=1))[0].rule_id == 11
        found = run([item(1, 90, phase="warm_up"), item(2, 1)], [WARM, lunge, static], counts(knee=1))
        assert found[0].candidate_id == 2

    def test_br4_a_dynamic_place_with_a_static_candidate_no_longer_prepares(self):
        swing = ex(1, loads={KNEE: "high"})
        static_swing = ex(2, mode="static", relaxation=True)  # relaxation: not checked itself
        hold = ex(3, mode="static", families=(5,))
        items = [item(1, 1, phase="warm_up"), item(2, 3)]
        assert run(items, [swing, static_swing, hold], counts(knee=4))[0].rule_id == 11

    def test_br5_a_replacement_keeps_the_static_share(self):
        lunge = ex(1, loads={KNEE: "high"})
        static = ex(2, mode="static")
        hold, dyn = ex(10, mode="static", families=(5,)), ex(20, families=(6,))
        library = [WARM, lunge, static, hold, dyn]
        items = [item(1, 90, phase="warm_up"), item(2, 1), item(3, 10), item(4, 20)]
        # 1 of 3 static is fine; a static replacement would make 2 of 3 = 67 %
        assert run(items, library, counts(knee=4))[0].rule_id == 11
        # an alternative does not count for BR5
        found = run(items, library, counts(knee=1))
        assert (found[0].rule_id, found[0].candidate_id) == (9, 2)

    def test_br6_a_candidate_that_needs_compensation_needs_one_later(self):
        lunge = ex(1, loads={KNEE: "high"})
        twist = ex(2, compensations=(30,))
        counter = ex(30, families=(4,))
        assert run([item(1, 1)], [lunge, twist, counter], counts(knee=4))[0].rule_id == 11
        found = run([item(1, 1), item(2, 30)], [lunge, twist, counter], counts(knee=4))
        assert found[0].candidate_id == 2

    def test_br6_the_original_s_compensation_stays_for_any_decision(self):
        twist = ex(1, compensations=(2,))
        counter = ex(2, families=(4,), loads={KNEE: "high"})
        other = ex(3, families=(4,))
        assert run([item(1, 1), item(2, 2)], [twist, counter, other], counts(knee=4))[0].rule_id == 11


class TestPairs:
    def test_a_left_right_pair_gets_one_card_with_an_asymmetric_candidate(self):
        lunge = ex(1, symmetric=False, loads={KNEE: "high"})
        symmetric = ex(2)
        one_side = ex(3, symmetric=False)
        items = [item(1, 1, side="left", reps=8), item(2, 1, side="right", reps=9)]
        found = run(items, [lunge, symmetric, one_side], counts(knee=4))
        assert len(found) == 1
        rec = found[0]
        assert (rec.plan_item_id, rec.pair_plan_item_id, rec.candidate_id) == (1, 2, 3)
        assert (rec.reps, rec.pair_reps) == (8, 9)

    def test_a_single_side_item_gets_only_an_asymmetric_candidate(self):
        lunge = ex(1, symmetric=False, loads={KNEE: "high"})
        symmetric = ex(2)
        found = run([item(1, 1, side="left")], [lunge, symmetric], counts(knee=4))
        assert found[0].rule_id == 11 and found[0].pair_plan_item_id is None


class TestRepetitions:
    def test_the_reps_are_kept_while_the_class_stays_within_5_minutes(self):
        lunge = ex(1, loads={KNEE: "high"}, rep=6)
        longer = ex(2, rep=12)
        found = run([item(1, 1, reps=10)], [lunge, longer], counts(knee=4), target=2)
        assert found[0].reps == 10  # 60 s -> 120 s, the target 2 min ±5 min

    def test_a_longer_candidate_gets_fewer_reps(self):
        lunge = ex(1, loads={KNEE: "high"}, rep=30)
        longer = ex(2, rep=60)
        # 10 x 30 s = 5 min; 10 x 60 s = 10 min, the target 5 min allows 10 min at most
        found = run([item(1, 1, reps=10)], [lunge, longer], counts(knee=4), target=5)
        assert found[0].reps == 10
        found = run([item(1, 1, reps=10)], [lunge, longer], counts(knee=4), target=4)
        assert found[0].reps == 9
        assert "9 repetitions instead of 10 to keep the class length" in found[0].explanation

    def test_a_shorter_candidate_gets_more_reps_both_sides_together(self):
        lunge = ex(1, symmetric=False, loads={KNEE: "high"}, rep=30)
        shorter = ex(2, symmetric=False, rep=15)
        items = [item(1, 1, side="left", reps=10), item(2, 1, side="right", reps=10)]
        # 600 s in the plan; with the candidate 300 s; the target 15 min needs at least 600 s
        found = run(items, [lunge, shorter], counts(knee=4), target=15)
        assert (found[0].reps, found[0].pair_reps) == (20, 20)
        assert "20 repetitions per side instead of 10" in found[0].explanation

    def test_a_candidate_that_alternates_sides_has_an_even_number(self):
        lunge = ex(1, loads={KNEE: "high"}, rep=30)
        sides = ex(2, symmetric=False, rep=60)
        # an odd number goes up to the next even one
        [rec] = run([item(1, 1, reps=5)], [lunge, sides], counts(knee=4))
        assert rec.reps == 6
        assert "6 repetitions instead of 5, an even number for both sides" in rec.explanation
        # 10 x 60 s = 10 min, the target 4 min allows 9 min: two repetitions fewer
        [rec] = run([item(1, 1, reps=10)], [lunge, sides], counts(knee=4), target=4)
        assert rec.reps == 8
        assert "8 repetitions instead of 10 to keep the class length" in rec.explanation

    def test_the_bounds_of_earlier_cards_count(self):
        a, b = ex(1, loads={KNEE: "high"}, rep=60), ex(2, loads={KNEE: "high"}, rep=60, families=(2,))
        a2, b2 = ex(3, rep=90), ex(4, rep=90, families=(2,))
        items = [item(1, 1, reps=5), item(2, 2, reps=5)]  # 600 s; target 9 min: 240..840 s
        found = run(items, [a, b, a2, b2], counts(knee=1), target=9)
        # the first longer: 750 s fits; both longer: 900 s -> the second gets 4 reps (810 s)
        assert [r.reps for r in found] == [5, 4]


class TestWalk:
    """All allowed candidates of a place, and another choice among them."""

    lunge = ex(1, "Lunge", loads={KNEE: "high"})
    squat = ex(2, "Squat", loads={KNEE: "high"})
    best = ex(3, "A stretch")
    second = ex(4, "B stretch")
    sore = ex(5, "C stretch", loads={KNEE: "high"})
    other = ex(6, "D stretch", families=(9,), muscles=(9,))

    def walk(self, items, c, **options):
        exercises = (self.lunge, self.squat, self.best, self.second, self.sore, self.other)
        library = {e.id: e for e in exercises}
        return walk(items, library, [], c, None, TEMPLATES, AREAS, **options)

    def test_every_allowed_candidate_best_first(self):
        (place,) = self.walk([item(1, 1)], counts(knee=5))
        assert [o.candidate_id for o in place.options] == [3, 4]
        assert place.selected is place.options[0]
        assert place.refused_id is None

    def test_another_allowed_choice_is_taken_with_its_own_explanation(self):
        (place,) = self.walk([item(1, 1)], counts(knee=5), choices={1: 4})
        assert (place.selected.candidate_id, place.refused_id) == (4, None)
        assert "B stretch" in place.selected.explanation

    @pytest.mark.parametrize("wanted", [5, 6, 2, 777], ids=["sore", "other goal", "in plan", "unknown"])
    def test_a_choice_outside_the_allowed_ones_is_refused(self, wanted):
        (place,) = self.walk([item(1, 1), item(2, 2)], counts(knee=5), choices={1: wanted})[:1]
        assert (place.selected.candidate_id, place.refused_id) == (3, wanted)

    def test_a_choice_changes_what_is_allowed_below(self):
        items = [item(1, 1), item(2, 2)]
        first, below = self.walk(items, counts(knee=5), choices={1: 4})
        assert [o.candidate_id for o in below.options] == [3]
        first, below = self.walk(items, counts(knee=5), choices={1: 4, 2: 4})
        assert (below.selected.candidate_id, below.refused_id) == (3, 4)

    def test_a_decided_place_stays_and_counts_for_the_places_above(self):
        items = [item(1, 1), item(2, 2)]
        fixed = {2: Fixed(candidate_id=3, reps=10, form="replacement")}
        (place,) = self.walk(items, counts(knee=5), fixed=fixed)
        assert place.selected.plan_item_id == 1
        assert [o.candidate_id for o in place.options] == [4]

    def test_a_choice_where_nothing_fits_stays_a_warning(self):
        items = [item(1, 1), item(2, 2), item(3, 3), item(4, 4)]
        (place, _) = self.walk(items, counts(knee=5), choices={1: 3})
        assert (place.options, place.selected.rule_id, place.refused_id) == ([], 11, 3)


def test_factors_text_and_the_main_part_notice():
    from app.services.recommendation_engine import Factor

    text = factors_text([Factor("discomfort", HIPS, 5), Factor("low_energy", None, 1)], 8, AREAS)
    assert text == (
        "5 of 8 participants (63%) reported discomfort in the pelvis and hips, 1 of 8 (13%) low energy"
    )
    items = [
        item(1, 1, phase="warm_up"),
        item(2, 2),
        item(3, 3, side="left"),
        item(4, 3, side="right"),
        item(5, 4),
    ]
    assert most_of_main_part_affected(items, {1, 2}) is False  # 1 of 3 main places
    assert most_of_main_part_affected(items, {2, 4}) is True  # 2 of 3 (the pair counts once)
