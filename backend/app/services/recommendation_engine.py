"""The recommendations BR9–BR11 (US4.1, US4.2): pure functions, no database.

The rules are those of the `rule` table, the source of truth (migration 0007,
decided by the author on 17 Dec 2026; docs/business-rules.md, "Recommendation
details"). In short:

- Triggers (BR9, BR10). Each factor is counted separately: discomfort in a body
  part, low energy, poor sleep; base = participants present, or the check-ins
  if there are more. Discomfort fires for an exercise with a high load on any
  joint of the body part; low energy and poor sleep fire for an exercise with
  the balance starting pose or difficulty 3. A factor of at least 50 % of the
  base and at least two people calls for a replacement, a smaller one for an
  alternative.
- Places. The plan is walked from top to bottom. A place is one item or a
  left/right pair of one exercise in one phase; it gets at most one
  recommendation with all its factors. If any factor calls for a replacement,
  it is a replacement, otherwise an alternative. One variant is shown.
- Candidates (BR11). A direct neighbour in the graphs: a member of one of the
  original's families, or a direct regression (an edge candidate -> original;
  from another family only a manual one). Never harder (an edge original ->
  candidate). It shares a main muscle, is active, is not in the plan and not the
  candidate of a place above; for one side or a pair it is asymmetric.
- Cascade. Each factor has its steps; with several factors step N meets step N
  of every factor (its last step if it has fewer). On each step first a
  same-level variation (a family member with no edge either way), then a
  regression. The candidate never adds a factor the original does not trigger
  and is never difficulty 3 when low energy or poor sleep was reported.
- Plan rules. The candidate keeps BR2–BR6 for any set of the coach's decisions
  on this and the places above: every place with a recommendation ends with
  either variant, so a rule must hold for both (worst case). BR5 counts only
  replacements; BR7 holds by construction (pairs, asymmetric candidates).
- BR8. The candidate keeps the repetitions of the original; if a bound of the
  plan (all longer variants taken / all shorter variants taken) leaves the
  target ±5 min, only its repetitions change, one at a time toward the target
  (both sides of a pair together), at least 1. A candidate that alternates
  sides (asymmetric, side both) has an even number: an odd one goes up by one,
  and it changes two at a time (28 Dec 2026). If no number fits, the one
  closest to the target is kept (the session check shows BR8 later).
- Ranking inside a step: lower load on the reported body parts, the original's
  own family first, the same starting pose, the same mode, more shared main
  muscles, fewer repetition changes, then the name.
- Nothing found: a warning with general advice (BR11).

Durations: the database gives the duration of one repetition of an exercise for
each side (item_duration_sec(1, ...), the only implementation of the formula);
an item lasts reps x that unit.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from app.services.plan_check import DURATION_TOLERANCE_SEC, STATIC_SHARE_LIMIT, pair_groups

HIGH = 3  # load levels as numbers: low 1, medium 2, high 3 (no load = 0)
LOAD_LEVELS = {"low": 1, "medium": 2, "high": 3}
MAX_REPS = 200  # the same limit as the plan builder API
DISCOMFORT, LOW_ENERGY, POOR_SLEEP = "discomfort", "low_energy", "poor_sleep"
VARIATION, REGRESSION = "variation", "regression"
ALTERNATIVE, REPLACEMENT = "alternative", "replacement"
RULE_ALTERNATIVE, RULE_REPLACEMENT, RULE_WARNING = 9, 10, 11


@dataclass(frozen=True)
class RecExercise:
    id: int
    name: str
    mode: str
    difficulty: int
    starting_pose: str
    is_symmetric: bool
    is_active: bool
    area_loads: Mapping[int, int]  # body area -> highest load of its joints (1..3)
    main_muscles: frozenset[int]
    main_areas: frozenset[int]  # body areas of the main joints and main muscles (BR4)
    all_areas: frozenset[int]  # body areas of all joints and muscles (BR4)
    families: frozenset[int]
    compensations: frozenset[int]  # acceptable compensating exercises (BR6)
    is_relaxation: bool
    unit_sec: Mapping[str, int]  # duration of one repetition by side: both, left, right

    def load_on(self, area_id: int) -> int:
        return self.area_loads.get(area_id, 0)

    @property
    def is_balance(self) -> bool:
        return self.starting_pose == "balance"


@dataclass(frozen=True)
class RecItem:
    id: int
    seq: int
    phase: str
    side: str
    reps: int
    exercise_id: int


@dataclass(frozen=True)
class Edge:
    """A progression: `harder` is a harder version of `easier`."""

    easier: int
    harder: int
    is_manual: bool


@dataclass(frozen=True)
class Counts:
    base: int  # participants present, or the check-ins if there are more
    checkins: int
    low_energy: int
    poor_sleep: int
    discomfort: Mapping[int, int]  # body area -> participants


@dataclass(frozen=True)
class Factor:
    kind: str  # discomfort, low_energy, poor_sleep
    body_area_id: int | None
    count: int


@dataclass
class Recommendation:
    plan_item_id: int
    pair_plan_item_id: int | None
    rule_id: int
    form: str
    candidate_id: int | None
    reps: int | None
    pair_reps: int | None
    factors: list[Factor]
    explanation: str

    @property
    def affected_count(self) -> int:
        return max(f.count for f in self.factors)


@dataclass
class _Place:
    items: list[RecItem]
    original: RecExercise
    candidate: RecExercise | None = None
    form: str | None = None  # set when the place has a recommendation with a candidate
    delta_sec: int = 0  # candidate duration - original duration over the items of the place

    @property
    def first_seq(self) -> int:
        return self.items[0].seq

    @property
    def last_seq(self) -> int:
        return self.items[-1].seq

    @property
    def phase(self) -> str:
        return self.items[0].phase

    @property
    def side(self) -> str:
        return self.items[0].side

    def variants(self) -> list[RecExercise]:
        """Both variants are possible while the coach has not decided (alternative: in class)."""
        return [self.original, self.candidate] if self.candidate else [self.original]

    def br5_variants(self) -> list[RecExercise]:
        """An alternative does not change the plan for BR5; only a replacement does."""
        return self.variants() if self.form == REPLACEMENT else [self.original]


@dataclass(frozen=True)
class _Step:
    """One step of a factor's cascade: which candidate types and which condition."""

    types: tuple[str, ...]
    test: Callable[[RecExercise], bool]
    detail: str | None  # why the candidate fits, for the explanation


@dataclass
class _Option:
    exercise: RecExercise
    type: str
    reps_delta: int
    rank: tuple


@dataclass
class _Library:
    exercises: Mapping[int, RecExercise]
    edges: Iterable[Edge]
    easier: dict[int, dict[int, bool]] = field(default_factory=dict)  # x -> {easier one: manual}
    harder: dict[int, set[int]] = field(default_factory=dict)  # x -> harder ones

    def __post_init__(self) -> None:
        for e in self.edges:
            self.easier.setdefault(e.harder, {})[e.easier] = e.is_manual
            self.harder.setdefault(e.easier, set()).add(e.harder)

    def linked(self, a: int, b: int) -> bool:
        return b in self.harder.get(a, ()) or a in self.harder.get(b, ())


def _factor_name(f: Factor, area_names: Mapping[int, str]) -> str:
    if f.kind == DISCOMFORT:
        return f"discomfort in the {area_names[f.body_area_id].lower()}"
    return "low energy" if f.kind == LOW_ENERGY else "poor sleep"


def _and_list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _share(count: int, base: int) -> int:
    """Per cent, half rounded up (5 of 8 = 63 %), not to the even number as round() does."""
    return (200 * count + base) // (2 * base)


def factors_text(factors: list[Factor], base: int, area_names: Mapping[int, str]) -> str:
    """'5 of 8 participants (63%) reported discomfort in the knee, 1 of 8 (13%) low energy'."""
    parts = []
    for n, f in enumerate(factors):
        lead = "participants " if n == 0 else ""
        verb = "reported " if n == 0 else ""
        parts.append(
            f"{f.count} of {base} {lead}({_share(f.count, base)}%) {verb}{_factor_name(f, area_names)}"
        )
    return ", ".join(parts)


def _place_factors(ex: RecExercise, counts: Counts) -> list[Factor]:
    """The check-in factors that fire for an exercise (BR9/BR10), strongest first."""
    found = [
        Factor(DISCOMFORT, area, n)
        for area, n in sorted(counts.discomfort.items())
        if n > 0 and ex.load_on(area) >= HIGH
    ]
    if ex.is_balance or ex.difficulty == 3:
        found += [
            Factor(k, None, n)
            for k, n in ((LOW_ENERGY, counts.low_energy), (POOR_SLEEP, counts.poor_sleep))
            if n > 0
        ]
    return sorted(found, key=lambda f: -f.count)


def _form(factors: list[Factor], base: int) -> str:
    replace = any(f.count >= 2 and 2 * f.count >= base for f in factors)
    return REPLACEMENT if replace else ALTERNATIVE


def _cascades(
    original: RecExercise, factors: list[Factor], area_names: Mapping[int, str]
) -> list[list[_Step]]:
    """The steps of each factor (BR11). Low energy and poor sleep share the same cascade."""
    cascades: list[list[_Step]] = []
    for f in factors:
        if f.kind != DISCOMFORT:
            continue
        area, name = f.body_area_id, area_names[f.body_area_id].lower()
        own = original.load_on(area)
        cascades.append(
            [
                _Step((VARIATION, REGRESSION), lambda c, a=area: c.load_on(a) == 0, f"no load on the {name}"),
                _Step(
                    (VARIATION, REGRESSION),
                    lambda c, a=area, o=own: c.load_on(a) < o,
                    f"a lower load on the {name}",
                ),
                _Step((REGRESSION,), lambda c: True, None),
            ]
        )
    if any(f.kind != DISCOMFORT for f in factors):
        if original.is_balance:
            cascades.append(
                [
                    _Step((VARIATION,), lambda c: not c.is_balance, "no balance needed"),
                    _Step((REGRESSION,), lambda c: not c.is_balance, "no balance needed"),
                    _Step((REGRESSION,), lambda c: True, None),
                ]
            )
        if original.difficulty == 3:
            cascades.append([_Step((REGRESSION,), lambda c: True, "a lower difficulty")])
    return cascades


def _merged_steps(cascades: list[list[_Step]]) -> list[tuple[tuple[str, ...], list[_Step]]]:
    """Step N of the card = step N of every factor (its last one if it has fewer)."""
    merged = []
    for n in range(max(len(c) for c in cascades)):
        steps = [c[min(n, len(c) - 1)] for c in cascades]
        types = tuple(t for t in (VARIATION, REGRESSION) if all(t in s.types for s in steps))
        if types:
            merged.append((types, steps))
    return merged


class _Planner:
    def __init__(
        self,
        places: list[_Place],
        library: _Library,
        counts: Counts,
        target_sec: int | None,
        base_total_sec: int,
    ) -> None:
        self.places = places
        self.library = library
        self.counts = counts
        self.target_sec = target_sec
        self.base_total = base_total_sec
        self.in_plan = {p.original.id for p in places}
        self.proposed: set[int] = set()

    # ---- the plan rules for any set of decisions (worst case) ----

    def _br2_br3(self, place: _Place, ex: RecExercise) -> bool:
        if place.phase == "warm_up" and ex.mode != "dynamic":
            return False
        return not (place.phase in ("warm_up", "cool_down") and ex.difficulty == 3)

    def _prepared(self, areas: frozenset[int], before_seq: int, exclude: _Place) -> bool:
        """BR4: an earlier place is dynamic for these body parts whatever the coach decides."""
        return any(
            p is not exclude
            and p.first_seq < before_seq
            and all(v.mode == "dynamic" and v.all_areas & areas for v in p.variants())
            for p in self.places
        )

    def _br4_warnings(self) -> set[tuple[int, int]]:
        """BR4 warnings as (place, exercise): a static variant without a preparing dynamic place."""
        return {
            (n, v.id)
            for n, place in enumerate(self.places)
            for v in place.variants()
            if v.mode == "static"
            and v.main_areas
            and not v.is_relaxation
            and not self._prepared(v.main_areas, place.first_seq, place)
        }

    def _br6_warnings(self) -> set[tuple[int, int]]:
        """BR6 warnings as (place, exercise): no later place is a compensating exercise of this
        variant whatever the coach decides (presence only, no distance)."""
        return {
            (n, v.id)
            for n, place in enumerate(self.places)
            for v in place.variants()
            if v.compensations
            and not any(
                q.first_seq > place.last_seq and all(w.id in v.compensations for w in q.variants())
                for q in self.places
            )
        }

    def _static_share(self) -> tuple[int, float]:
        """BR5 worst case: a main-part place counts as static if either variant is static."""
        main = [p for p in self.places if p.phase == "main"]
        static = sum(any(v.mode == "static" for v in p.br5_variants()) for p in main)
        return static, (static / len(main) if main else 0.0)

    def _keeps_rules(self, place: _Place, cand: RecExercise, form: str) -> bool:
        if not self._br2_br3(place, cand):
            return False
        before = (self._br4_warnings(), self._br6_warnings(), self._static_share())
        place.candidate, place.form = cand, form
        try:
            after = (self._br4_warnings(), self._br6_warnings(), self._static_share())
        finally:
            place.candidate, place.form = None, None
        if not after[0] <= before[0] or not after[1] <= before[1]:
            return False
        (static_before, share_before), (static_after, share_after) = before[2], after[2]
        # BR5: within 40 %, or the plan was already above it and gets no more static places
        return share_after <= STATIC_SHARE_LIMIT or (
            share_before > STATIC_SHARE_LIMIT and static_after <= static_before
        )

    # ---- BR8: the candidate's repetitions ----

    def _bounds(self, extra_delta: int) -> tuple[int, int]:
        """The plan duration with all shorter / all longer variants taken (any set of decisions)."""
        deltas = [p.delta_sec for p in self.places if p.candidate] + [extra_delta]
        shortest = self.base_total + sum(d for d in deltas if d < 0)
        longest = self.base_total + sum(d for d in deltas if d > 0)
        return shortest, longest

    def _deviation(self, extra_delta: int) -> int:
        """How far the bounds leave the target ±5 min (0 = within)."""
        shortest, longest = self._bounds(extra_delta)
        low, high = self.target_sec - DURATION_TOLERANCE_SEC, self.target_sec + DURATION_TOLERANCE_SEC
        return max(0, low - shortest, longest - high)

    def _delta(self, place: _Place, cand: RecExercise, change: int) -> int:
        return sum(
            (i.reps + change) * cand.unit_sec[i.side] - i.reps * place.original.unit_sec[i.side]
            for i in place.items
        )

    def _reps_change(self, place: _Place, cand: RecExercise) -> int:
        """The change of the candidate's repetitions (both sides of a pair together): 0 while the
        plan stays within ±5 min; else one at a time toward the target until it fits, at least 1.
        If no number fits, the change closest to the target (0 if none is closer)."""
        # alternating sides: an even total, so two at a time
        size = 2 if place.side == "both" and not cand.is_symmetric else 1
        start = place.items[0].reps % size
        if self.target_sec is None:
            return start
        best_dev = self._deviation(self._delta(place, cand, start))
        if best_dev == 0:
            return start
        shortest, longest = self._bounds(self._delta(place, cand, start))
        too_long = longest - (self.target_sec + DURATION_TOLERANCE_SEC)
        too_short = (self.target_sec - DURATION_TOLERANCE_SEC) - shortest
        step = -size if too_long >= too_short else size
        best, change = start, start
        while True:
            change += step
            reps = [i.reps + change for i in place.items]
            if min(reps) < 1 or max(reps) > MAX_REPS:
                return best
            dev = self._deviation(self._delta(place, cand, change))
            if dev == 0:
                return change
            if dev < best_dev:
                best, best_dev = change, dev

    # ---- the candidate search ----

    def _candidate_type(self, original: RecExercise, cand: RecExercise) -> str | None:
        if cand.id in self.library.harder.get(original.id, ()):
            return None  # a harder version is never offered
        manual = self.library.easier.get(original.id, {}).get(cand.id)
        shares_family = bool(original.families & cand.families)
        if manual is not None and (shares_family or manual):
            return REGRESSION
        if shares_family and not self.library.linked(original.id, cand.id):
            return VARIATION
        return None

    def _allowed(self, place: _Place, factors: list[Factor], cand: RecExercise) -> bool:
        """Conditions for every step: active, a main muscle, not in the plan, no new factor."""
        original = place.original
        if (
            not cand.is_active
            or cand.id == original.id
            or cand.id in self.in_plan
            or cand.id in self.proposed
        ):
            return False
        if not cand.main_muscles & original.main_muscles:
            return False
        if place.side != "both" and cand.is_symmetric:
            return False
        own_areas = {f.body_area_id for f in factors if f.kind == DISCOMFORT}
        for area, n in self.counts.discomfort.items():
            if n > 0 and area not in own_areas and cand.load_on(area) >= HIGH:
                return False
        if self.counts.low_energy or self.counts.poor_sleep:
            if cand.difficulty == 3:
                return False
            if cand.is_balance and not original.is_balance:
                return False
        return True

    def _rank(self, place: _Place, factors: list[Factor], cand: RecExercise, change: int) -> tuple:
        original = place.original
        areas = [f.body_area_id for f in factors if f.kind == DISCOMFORT]
        return (
            max((cand.load_on(a) for a in areas), default=0),
            0 if original.families & cand.families else 1,
            0 if cand.starting_pose == original.starting_pose else 1,
            0 if cand.mode == original.mode else 1,
            -len(cand.main_muscles & original.main_muscles),
            abs(change),
            cand.name,
        )

    def search(self, place: _Place, factors: list[Factor], form: str, area_names: Mapping[int, str]):
        """The first step of the merged cascade that finds a candidate: (option, steps) or None."""
        pool = [c for c in self.library.exercises.values() if self._allowed(place, factors, c)]
        for types, steps in _merged_steps(_cascades(place.original, factors, area_names)):
            for kind in types:
                options = []
                for cand in pool:
                    if self._candidate_type(place.original, cand) != kind:
                        continue
                    if not all(s.test(cand) for s in steps) or not self._keeps_rules(place, cand, form):
                        continue
                    change = self._reps_change(place, cand)
                    options.append(_Option(cand, kind, change, self._rank(place, factors, cand, change)))
                if options:
                    return min(options, key=lambda o: o.rank), steps
        return None

    def accept(self, place: _Place, option: _Option, form: str) -> None:
        place.candidate, place.form = option.exercise, form
        place.delta_sec = self._delta(place, option.exercise, option.reps_delta)
        self.proposed.add(option.exercise.id)


def _reason(place: _Place, option: _Option, steps: list[_Step]) -> str:
    cand = option.exercise
    if option.type == VARIATION:
        level = "same level, another execution"
    elif place.original.families & cand.families:
        level = "a gentler version of the same stretch"
    else:
        level = "an easier exercise"
    details = []
    for s in steps:
        if s.detail and s.detail not in details:
            details.append(s.detail)
    text = ", ".join([level, *details])
    if option.reps_delta:
        first = place.items[0]
        side = " per side" if len(place.items) > 1 else ""
        reps = first.reps + option.reps_delta
        why = (
            ", an even number for both sides"
            if option.reps_delta == 1 and first.side == "both" and not cand.is_symmetric
            else " to keep the class length"
        )
        text += f"; {reps} repetitions{side} instead of {first.reps}{why}"
    return text


def recommend(
    items: list[RecItem],
    exercises: Mapping[int, RecExercise],
    edges: Iterable[Edge],
    counts: Counts,
    target_duration_min: int | None,
    templates: Mapping[int, str],
    area_names: Mapping[int, str],
) -> list[Recommendation]:
    """The recommendations of a session, in class order (empty without check-ins)."""
    if counts.checkins == 0 or not items:
        return []
    groups = pair_groups(items, lambda i: i.exercise_id)
    places = [_Place(group, exercises[group[0].exercise_id]) for group in groups]
    base_total = sum(i.reps * exercises[i.exercise_id].unit_sec[i.side] for i in items)
    target_sec = target_duration_min * 60 if target_duration_min is not None else None
    planner = _Planner(places, _Library(exercises, edges), counts, target_sec, base_total)

    result = []
    for place in places:
        factors = _place_factors(place.original, counts)
        if not factors:
            continue
        form = _form(factors, counts.base)
        found = planner.search(place, factors, form, area_names)
        first, pair = place.items[0], (place.items[1] if len(place.items) > 1 else None)
        if found is None:
            names = _and_list([_factor_name(f, area_names) for f in factors])
            result.append(
                Recommendation(
                    first.id,
                    pair.id if pair else None,
                    RULE_WARNING,
                    form,
                    None,
                    None,
                    None,
                    factors,
                    templates[RULE_WARNING].format(exercise=place.original.name, factor=names),
                )
            )
            continue
        option, steps = found
        planner.accept(place, option, form)
        rule = RULE_REPLACEMENT if form == REPLACEMENT else RULE_ALTERNATIVE
        result.append(
            Recommendation(
                first.id,
                pair.id if pair else None,
                rule,
                form,
                option.exercise.id,
                first.reps + option.reps_delta,
                pair.reps + option.reps_delta if pair else None,
                factors,
                templates[rule].format(
                    factors=factors_text(factors, counts.base, area_names),
                    candidate=option.exercise.name,
                    exercise=place.original.name,
                    reason=_reason(place, option, steps),
                ),
            )
        )
    return result


def most_of_main_part_affected(items: list[RecItem], recommended_item_ids: set[int]) -> bool:
    """More than half of the main-part places have a recommendation: the coach sees a notice."""
    main = [g for g in pair_groups(items, lambda i: i.exercise_id) if g[0].phase == "main"]
    affected = sum(any(i.id in recommended_item_ids for i in g) for g in main)
    return bool(main) and affected * 2 > len(main)
