"""The plan check BR1–BR8 (US2.2): pure functions over a list of plan items.

The rules are those of the `rule` table (db/03_reference_data.sql); the texts
shown to the coach are its `explanation` templates, filled in here. All
results are warnings: the coach decides, nothing is blocked. The function
needs no database, so it can also check the concrete plan of a session and
the candidates of the recommendations later.

Details decided by the author on 15 Dec 2026, written into the rule texts by
migration 0007 (17 Dec 2026):
- BR1: an empty plan gets one warning and no other rule runs; an empty phase
  is named, and the other rules run on the rest.
- BR4: the body parts of the static exercise's MAIN joints and muscles; at
  least one earlier dynamic exercise must involve one of these body parts
  with any of its joints or muscles (main or secondary). Stato-dynamic does
  not count as dynamic. Exercises of the family "relaxation" (also when they
  belong to other families too) are not checked: a resting pose needs no
  warming up.
- BR5: a left/right pair of one exercise counts as one exercise, like one
  item with side `both`. More than 40 % gives the warning.
- BR6: one of the compensating exercises follows, however far (the distance
  hint was removed on 17 Dec 2026); for a left/right pair it follows the
  second item.
- BR7: `left` in a phase needs `right` of the same exercise in that phase and
  the other way round; `both` satisfies the rule by itself; reps and the
  number of items are not compared.
- BR8: skipped while the target duration is empty.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

STATIC_SHARE_LIMIT = 0.40  # BR5
DURATION_TOLERANCE_SEC = 5 * 60  # BR8: ±5 minutes
RELAXATION_FAMILY = "relaxation"  # BR4 is not checked for its members

PHASES = ("warm_up", "main", "cool_down")
PHASE_NAMES = {"warm_up": "warm-up", "main": "main part", "cool_down": "cool-down"}
MODE_NAMES = {"static": "static", "stato_dynamic": "stato-dynamic", "dynamic": "dynamic"}


class Placed(Protocol):
    """An item with its place in the class (plan check items, recommendation items)."""

    @property
    def seq(self) -> int: ...
    @property
    def phase(self) -> str: ...
    @property
    def side(self) -> str: ...


@dataclass(frozen=True)
class CheckExercise:
    id: int
    name: str
    mode: str
    difficulty: int
    is_symmetric: bool
    main_areas: frozenset[int]  # body areas of the main joints and main muscles
    all_areas: frozenset[int]  # body areas of all joints and muscles
    compensations: tuple[tuple[int, str], ...] = ()  # (id, name) of the acceptable compensating exercises
    is_relaxation: bool = False  # a member of the family "relaxation" (BR4 is not checked)


@dataclass(frozen=True)
class CheckItem:
    id: int
    seq: int  # 1..n over the whole plan in class order
    phase: str
    side: str
    duration_sec: int
    exercise: CheckExercise


@dataclass
class CheckWarning:
    rule_id: int
    message: str
    item_ids: list[int] = field(default_factory=list)


class _Collector:
    """Warnings in rule order; one warning per (rule, key), so a left/right pair gives one warning."""

    def __init__(self, templates: dict[int, str]) -> None:
        self._templates = templates
        self._warnings: dict[tuple, CheckWarning] = {}

    def add(self, rule_id: int, key: tuple, item_ids: list[int], **values) -> None:
        existing = self._warnings.get((rule_id, *key))
        if existing:
            existing.item_ids.extend(i for i in item_ids if i not in existing.item_ids)
            return
        message = self._templates[rule_id].format(**values)
        self._warnings[(rule_id, *key)] = CheckWarning(rule_id, message, list(item_ids))

    def result(self) -> list[CheckWarning]:
        return sorted(self._warnings.values(), key=lambda w: (w.rule_id, min(w.item_ids, default=0)))


def pair_groups[T: Placed](items: list[T], exercise_id: Callable[[T], int]) -> list[list[T]]:
    """Group items (with seq, phase and side) into places: a left item and a right item of the
    same exercise in the same phase form one pair, joined in class order (the first left with
    the first right); every other item stands alone. Used by the plan check (BR5, BR6) and by
    the recommendations (one recommendation per place)."""
    groups: list[list[T]] = []
    open_sides: dict[tuple[int, str, str], list[list[T]]] = defaultdict(list)
    for item in sorted(items, key=lambda i: i.seq):
        if item.side == "both":
            groups.append([item])
            continue
        key = (exercise_id(item), item.phase)
        other = "right" if item.side == "left" else "left"
        waiting = open_sides[(*key, other)]
        if waiting:
            waiting.pop(0).append(item)
        else:
            group = [item]
            groups.append(group)
            open_sides[(*key, item.side)].append(group)
    return groups


def _and_list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def check_plan(
    items: list[CheckItem], target_duration_min: int | None, templates: dict[int, str]
) -> list[CheckWarning]:
    out = _Collector(templates)
    items = sorted(items, key=lambda i: i.seq)

    # BR1: three phases in this order (the order is given by the phase of each item)
    if not items:
        out.add(1, (), [], problem="the plan has no exercises")
        return out.result()
    present = {i.phase for i in items}
    missing = [PHASE_NAMES[p] for p in PHASES if p not in present]
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        out.add(1, (), [], problem=f"the {_and_list(missing)} {verb} missing")

    for item in items:
        ex = item.exercise
        # BR2: the warm-up contains only dynamic exercises
        if item.phase == "warm_up" and ex.mode != "dynamic":
            out.add(2, (ex.id,), [item.id], exercise=ex.name, mode=MODE_NAMES[ex.mode])
        # BR3: no high-difficulty exercise in the warm-up or the cool-down
        if item.phase in ("warm_up", "cool_down") and ex.difficulty == 3:
            out.add(3, (ex.id, item.phase), [item.id], exercise=ex.name, phase=PHASE_NAMES[item.phase])
        # BR4: a static exercise is preceded by a dynamic one for the same body part
        if ex.mode == "static" and ex.main_areas and not ex.is_relaxation:
            warmed = any(
                earlier.exercise.mode == "dynamic" and earlier.exercise.all_areas & ex.main_areas
                for earlier in items
                if earlier.seq < item.seq
            )
            if not warmed:
                out.add(4, (ex.id,), [item.id], exercise=ex.name)

    groups = pair_groups(items, lambda i: i.exercise.id)

    # BR5: static exercises are at most 40 % of the main part (pairs count once)
    main = [g for g in groups if g[0].phase == "main"]
    static = [g for g in main if g[0].exercise.mode == "static"]
    if main and len(static) / len(main) > STATIC_SHARE_LIMIT:
        out.add(
            5,
            (),
            [i.id for g in static for i in g],
            share=round(100 * len(static) / len(main)),
        )

    # BR6: one of the compensating exercises follows, however far
    for group in groups:
        ex = group[0].exercise
        if not ex.compensations:
            continue
        anchor = group[-1]  # the second item of a pair
        options = {cid for cid, _ in ex.compensations}
        if any(i.seq > anchor.seq and i.exercise.id in options for i in items):
            continue
        names = ", ".join(f'"{name}"' for _, name in sorted(ex.compensations, key=lambda c: c[1]))
        out.add(6, (anchor.id,), [i.id for i in group], exercise=ex.name, options=names)

    # BR7: an asymmetric exercise on both sides within the same phase
    sides: dict[tuple[int, str], set[str]] = defaultdict(set)
    for item in items:
        sides[(item.exercise.id, item.phase)].add(item.side)
    for item in items:
        present_sides = sides[(item.exercise.id, item.phase)]
        if item.side != "both" and "both" not in present_sides and len(present_sides) == 1:
            out.add(
                7,
                (item.exercise.id, item.phase),
                [item.id],
                exercise=item.exercise.name,
                side=item.side,
                phase=PHASE_NAMES[item.phase],
            )

    # BR8: the calculated duration is within ±5 minutes of the target
    if target_duration_min is not None:
        total = sum(i.duration_sec for i in items)
        if abs(total - target_duration_min * 60) > DURATION_TOLERANCE_SEC:
            out.add(8, (), [], plan_minutes=round(total / 60), target_minutes=target_duration_min)

    return out.result()
