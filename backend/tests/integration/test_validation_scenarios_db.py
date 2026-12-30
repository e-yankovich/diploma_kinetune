"""The validation scenarios of the recommendations (NFR12) on the real library.

The scenarios are in tests/validation/scenarios.json: a class plan, what the group of eight
reported, the coach's expected answers (written before the platform's answer was shown) and the
answer of the platform.

Two parts:
- the scenarios: the platform still gives the recorded answer, at least 90 % match the coach;
- the invariants: no candidate from outside the library and no new warning of the plan check
  (BR1–BR8), in the scenarios and for every exercise of the library that can trigger, put into
  every plan. The plan check is separate code from the recommendation engine.

Skipped unless TEST_DATABASE=1. Nothing is written to the database.
"""

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path

import pytest
from sqlalchemy import text

from app.repositories.recommendation_repository import SqlAlchemyRecommendationRepository
from app.services.plan_check import CheckExercise, CheckItem, check_plan
from app.services.recommendation_engine import (
    HARD,
    HIGH,
    REPLACEMENT,
    Counts,
    Edge,
    RecExercise,
    RecItem,
    Recommendation,
    recommend,
    walk,
)
from tests.integration.test_plan_builder_db import rolled_back

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)

SCENARIOS = json.loads(
    (Path(__file__).parents[1] / "validation" / "scenarios.json").read_text(encoding="utf-8")
)
NO_CHANGE, REMINDER = "no change", "reminder"  # answers without an exercise
ENERGY = ("low_energy", "poor_sleep")
MATCH_TARGET = 0.9  # NFR12


@dataclass(frozen=True)
class Library:
    exercises: dict[int, RecExercise]
    by_name: dict[str, RecExercise]
    edges: list[Edge]
    rule_texts: dict[int, str]  # rules 9–11
    check_texts: dict[int, str]  # rules 1–8
    areas: dict[str, int]  # code -> id
    checkin_areas: frozenset[str]  # the body parts a participant can choose
    area_names: dict[int, str]


@pytest.fixture(scope="module")
def library() -> Library:
    async def load(session) -> Library:
        repository = SqlAlchemyRecommendationRepository(session)
        data = await repository.engine_input(1)
        # the test data takes one exercise out; the scenarios use the whole library
        exercises = {i: replace(e, is_active=True) for i, e in data.exercises.items()}
        rows = await session.execute(
            text("SELECT id, code, name_en, is_in_checkin FROM kinetune.body_area ORDER BY id")
        )
        areas = list(rows)
        return Library(
            exercises,
            {e.name: e for e in exercises.values()},
            data.edges,
            data.templates,
            await repository.check_templates(),
            {a.code: a.id for a in areas},
            frozenset(a.code for a in areas if a.is_in_checkin),
            {a.id: a.name_en for a in areas},
        )

    return rolled_back(load)


# ---- helpers ----


def plan_items(library: Library, plan: dict[str, list[str]]) -> list[RecItem]:
    """The items as the plan builder adds them: 2 repetitions for static, 10 for the rest; a held
    one-sided exercise as a left/right pair."""
    items: list[RecItem] = []
    for phase, names in plan.items():
        for name in names:
            ex = library.by_name[name]
            pair = ex.mode != "dynamic" and not ex.is_symmetric
            for side in ("left", "right") if pair else ("both",):
                n = len(items) + 1
                items.append(RecItem(n, n, phase, side, 2 if ex.mode == "static" else 10, ex.id))
    return items


def counts(library: Library, reported: dict[str, int], present: int) -> Counts:
    return Counts(
        base=present,
        checkins=present,
        low_energy=reported.get("low_energy", 0),
        poor_sleep=reported.get("poor_sleep", 0),
        discomfort={library.areas[k]: n for k, n in reported.items() if k not in ENERGY},
    )


def target_minutes(library: Library, items: list[RecItem]) -> int:
    """The target of a plan that keeps BR8: its own duration, in whole minutes."""
    seconds = sum(i.reps * library.exercises[i.exercise_id].unit_sec[i.side] for i in items)
    return max(1, round(seconds / 60))


def answers(library: Library, items: list[RecItem], c: Counts) -> list[Recommendation]:
    target = target_minutes(library, items)
    return recommend(
        items, library.exercises, library.edges, c, target, library.rule_texts, library.area_names
    )


def warnings(library: Library, items: list[RecItem], target: int, *, static_share: bool) -> set[tuple]:
    """The plan-check warnings as (rule, items, exercises of these items)."""
    exercises = library.exercises
    check = [
        CheckItem(
            i.id,
            i.seq,
            i.phase,
            i.side,
            i.reps * exercises[i.exercise_id].unit_sec[i.side],
            CheckExercise(
                e.id,
                e.name,
                e.mode,
                e.difficulty,
                e.is_symmetric,
                e.main_areas,
                e.all_areas,
                tuple((c, exercises[c].name) for c in e.compensations),
                e.is_relaxation,
            ),
        )
        for i in items
        for e in (exercises[i.exercise_id],)
    ]
    used = {i.id: i.exercise_id for i in items}
    return {
        (w.rule_id, *((i, used[i]) for i in w.item_ids)) if w.rule_id != 5 else (5,)
        for w in check_plan(check, target, library.check_texts)
        if static_share or w.rule_id != 5
    }


def decisions(recs: list[Recommendation]) -> Iterator[tuple[Recommendation, ...]]:
    """Every set of accepted suggestions; with many places: each one alone and all together."""
    recs = [r for r in recs if r.candidate_id is not None]
    if len(recs) <= 4:
        for n in range(1, len(recs) + 1):
            yield from combinations(recs, n)
    else:
        yield from ((r,) for r in recs)
        yield tuple(recs)


def problems(library: Library, items: list[RecItem], recs: list[Recommendation]) -> list[str]:
    """What breaks the promise of NFR12: a candidate that is not a library exercise or is already
    in the plan, or a plan-check warning that the plan did not have before."""
    found = []
    in_plan = {i.exercise_id for i in items}
    for r in recs:
        if r.candidate_id is not None and (
            r.candidate_id not in library.exercises or r.candidate_id in in_plan
        ):
            found.append(f"candidate {r.candidate_id}")
    target = target_minutes(library, items)
    for accepted in decisions(recs):
        changes = {r.plan_item_id: (r.candidate_id, r.reps) for r in accepted}
        changes |= {
            r.pair_plan_item_id: (r.candidate_id, r.pair_reps) for r in accepted if r.pair_plan_item_id
        }
        changed = [
            replace(i, exercise_id=changes[i.id][0], reps=changes[i.id][1]) if i.id in changes else i
            for i in items
        ]
        # an alternative is done by a part of the group: it does not count for the static share
        whole_group = all(r.form == REPLACEMENT for r in accepted)
        before = warnings(library, items, target, static_share=whole_group)
        after = warnings(library, changed, target, static_share=whole_group)
        found += [
            f"BR{w[0]} after {[library.exercises[r.candidate_id].name for r in accepted]}"
            for w in after - before
        ]
    return found


def platform_answer(library: Library, scenario: dict) -> tuple[str, str | None, list[str]]:
    """(answer, form, problems) of the platform for the exercise the scenario is about."""
    items = plan_items(library, scenario["plan"])
    recs = answers(library, items, counts(library, scenario["reported"], scenario["present"]))
    exercise = library.by_name[scenario["exercise"]].id
    place = next(i.id for i in items if i.exercise_id == exercise)
    assert all(r.plan_item_id == place for r in recs), "a scenario is about one exercise"
    if not recs:
        return NO_CHANGE, None, []
    candidate = recs[0].candidate_id
    name = REMINDER if candidate is None else library.exercises[candidate].name
    return name, recs[0].form, problems(library, items, recs)


# ---- the scenarios ----


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: f"scenario-{s['id']}")
def test_the_platform_gives_the_recorded_answer(library, scenario):
    answer, form, broken = platform_answer(library, scenario)
    assert answer == scenario["platform"]
    assert form in (scenario["form"], None)
    assert broken == []
    assert (answer in scenario["best"] + scenario["accepted"]) == scenario["match"]


def test_the_match_rate_reaches_the_target():
    matches = sum(s["platform"] in s["best"] + s["accepted"] for s in SCENARIOS)
    assert matches / len(SCENARIOS) >= MATCH_TARGET


def test_the_expected_answers_are_library_exercises(library):
    for s in SCENARIOS:
        names = {*s["best"], *s["accepted"], s["platform"]} - {NO_CHANGE, REMINDER}
        assert names <= library.by_name.keys(), s["id"]


# ---- the whole library ----


def reports_for(library: Library, ex: RecExercise) -> list[str]:
    """What a participant can report so that the platform reacts to this exercise."""
    found = [c for c in sorted(library.checkin_areas) if ex.load_on(library.areas[c]) >= HIGH]
    return found + (list(ENERGY) if ex.is_balance or ex.difficulty == HARD else [])


def plans_with(ex: RecExercise) -> Iterator[tuple[str, dict[str, list[str]]]]:
    """Every scenario plan with this exercise in the place of the scenario's one: the whole plan,
    and the plan without everything before that place (nothing prepares a static exercise, BR4)."""
    for scenario in SCENARIOS:
        whole: dict[str, list[str]] = {}
        unprepared: dict[str, list[str]] = {}
        reached = False
        for phase, names in scenario["plan"].items():
            whole[phase], unprepared[phase] = [], []
            for name in names:
                here = name == scenario["exercise"]
                if name == ex.name and not here:
                    continue  # the exercise is in the plan once
                reached = reached or here
                whole[phase].append(ex.name if here else name)
                if reached:
                    unprepared[phase].append(ex.name if here else name)
        yield f"{scenario['id']}", whole
        yield f"{scenario['id']} unprepared", unprepared


def test_no_suggestion_breaks_the_plan_rules_for_any_exercise_that_can_trigger(library):
    """Every such exercise in every plan, with every report that concerns it, for a part of the
    group (3 of 8) and for the whole group (5 of 8)."""
    broken, cases, suggestions = [], 0, 0
    for ex in library.exercises.values():
        for report in reports_for(library, ex):
            for plan_name, plan in plans_with(ex):
                items = plan_items(library, plan)
                for reported in (3, 5):
                    recs = answers(library, items, counts(library, {report: reported}, 8))
                    cases += 1
                    suggestions += sum(r.candidate_id is not None for r in recs)
                    broken += [
                        (ex.name, report, reported, plan_name, p) for p in problems(library, items, recs)
                    ]
    print(f"{cases} cases, {suggestions} suggestions")
    assert cases > 5000 and suggestions > 4000
    assert broken == []


def test_no_allowed_choice_breaks_the_plan_rules(library):
    """The places of a class with two reports at once, and every candidate the rules allow at each
    place, not only the first one: whichever is chosen, the plan rules hold."""
    kinds = [*sorted(library.checkin_areas), *ENERGY]
    broken, choices = [], 0
    for scenario in SCENARIOS:
        items = plan_items(library, scenario["plan"])
        data = (library.exercises, library.edges)
        texts = (target_minutes(library, items), library.rule_texts, library.area_names)
        for reports in combinations(kinds, 2):
            c = counts(library, dict(zip(reports, (3, 5), strict=True)), 8)
            for place in walk(items, *data, c, *texts):
                for option in place.options:
                    wanted = {option.plan_item_id: option.candidate_id}
                    found = walk(items, *data, c, *texts, choices=wanted)
                    assert all(p.refused_id is None for p in found)
                    choices += 1
                    recs = [p.selected for p in found]
                    broken += [(scenario["id"], reports, wanted, p) for p in problems(library, items, recs)]
    print(f"{choices} choices")
    assert choices > 1000
    assert broken == []
