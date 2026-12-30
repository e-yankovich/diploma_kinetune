"""The recommendations BR9–BR11 (US4.1, US4.2): pure functions, no database.

The rules are those of the `rule` table, the source of truth (migrations 0007 and 0010,
decided by the author on 17 and 29 Dec 2026; docs/business-rules.md, "Recommendation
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
- Candidates (BR11, revised 29 Dec 2026). A direct neighbour in the graphs: a
  member of one of the original's families, or a direct regression (an edge
  candidate -> original; from another family only a manual one). Never harder:
  no edge original -> candidate and no higher difficulty. It shares a main
  muscle, is active, is not in the plan and not the candidate of a place above;
  for one side or a pair it is asymmetric.
- It fits every factor of the place: a lower load on each reported body part
  that fired; with low energy or poor sleep never difficulty 3 and never the
  balance pose. It never adds a factor the original does not trigger.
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
- Ranking: a little easier, not the easiest. The goal (the first main muscle of
  the original, else the second, …), the difficulty (medium for a medium or
  hard original, easy last), the same mode (for a static original only when an
  earlier exercise of the plan works this goal dynamically, else dynamic first;
  not for relaxation), more shared main muscles, the original's own family,
  symmetric for symmetric and one-sided for one-sided, the same starting pose
  (else the pose of the exercise planned right before it in the class), a lower
  load on the reported body parts, fewer repetition changes, then the name.
- Nothing found: a warning with general advice (BR11).

`recommend()` gives the answer of the rules: the first candidate of the ranking at every
place. `walk()` is the same calculation with all allowed candidates of every place, and with
another choice among them: a choice is taken only if the rules above allow it together with
the choices at the places above.

Durations: the database gives the duration of one repetition of an exercise for
each side (item_duration_sec(1, ...), the only implementation of the formula);
an item lasts reps x that unit.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from app.services.plan_check import DURATION_TOLERANCE_SEC, STATIC_SHARE_LIMIT, pair_groups

HARD, MEDIUM = 3, 2  # difficulty
HIGH = 3  # load levels as numbers: low 1, medium 2, high 3 (no load = 0)
LOAD_LEVELS = {"low": 1, "medium": 2, "high": 3}
MAX_REPS = 200  # the same limit as the plan builder API
DISCOMFORT, LOW_ENERGY, POOR_SLEEP = "discomfort", "low_energy", "poor_sleep"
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
    main_muscles: tuple[int, ...]  # in the order of the goals: the first is the main one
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


@dataclass(frozen=True)
class Fixed:
    """A recommendation that stays as it is (the coach has decided on it). Accepted or declined,
    both variants stay possible for the rules: the coach can still undo the decision."""

    candidate_id: int
    reps: int
    form: str


@dataclass
class PlaceResult:
    """A place that needs a change, with every candidate the rules allow there."""

    options: list[Recommendation]  # best first; empty = nothing suitable in the library
    selected: Recommendation  # the choice, else the first option, else the warning
    refused_id: int | None = None  # the choice that the rules do not allow here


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


@dataclass
class _Option:
    exercise: RecExercise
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
    if ex.is_balance or ex.difficulty == HARD:
        found += [
            Factor(k, None, n)
            for k, n in ((LOW_ENERGY, counts.low_energy), (POOR_SLEEP, counts.poor_sleep))
            if n > 0
        ]
    return sorted(found, key=lambda f: -f.count)


def _form(factors: list[Factor], base: int) -> str:
    replace = any(f.count >= 2 and 2 * f.count >= base for f in factors)
    return REPLACEMENT if replace else ALTERNATIVE


def _goal(original: RecExercise, cand: RecExercise) -> int:
    """Which goal of the original the candidate keeps: 0 = the main one (they share a muscle)."""
    return next(n for n, m in enumerate(original.main_muscles) if m in cand.main_muscles)


def _eases(original: RecExercise, cand: RecExercise, factors: list[Factor]) -> bool:
    """The candidate is easier in what was reported (BR11), for every factor of the place."""
    return all(
        cand.load_on(f.body_area_id) < original.load_on(f.body_area_id)
        if f.kind == DISCOMFORT
        else cand.difficulty < HARD and not cand.is_balance
        for f in factors
    )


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
        # BR5: within 65 %, or the plan was already above it and gets no more static places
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

    def _is_neighbour(self, original: RecExercise, cand: RecExercise) -> bool:
        """A family member or a direct regression (another family: manual only), never harder."""
        if cand.difficulty > original.difficulty or cand.id in self.library.harder.get(original.id, ()):
            return False
        manual = self.library.easier.get(original.id, {}).get(cand.id, False)
        return manual or bool(original.families & cand.families)

    def _allowed(self, place: _Place, factors: list[Factor], cand: RecExercise) -> bool:
        """Active, a shared main muscle, not in the plan, a neighbour, easier, no new factor."""
        original = place.original
        if (
            not cand.is_active
            or cand.id == original.id
            or cand.id in self.in_plan
            or cand.id in self.proposed
        ):
            return False
        if not set(cand.main_muscles) & set(original.main_muscles):
            return False
        if not self._is_neighbour(original, cand) or not _eases(original, cand, factors):
            return False
        if place.side != "both" and cand.is_symmetric:
            return False
        own_areas = {f.body_area_id for f in factors if f.kind == DISCOMFORT}
        for area, n in self.counts.discomfort.items():
            if n > 0 and area not in own_areas and cand.load_on(area) >= HIGH:
                return False
        if self.counts.low_energy or self.counts.poor_sleep:
            if cand.difficulty == HARD:
                return False
            if cand.is_balance and not original.is_balance:
                return False
        return True

    def _wanted_mode(self, place: _Place, cand: RecExercise) -> str:
        """The mode of the original; for a static one dynamic, unless an earlier place works the
        goal dynamically whatever the coach decides (relaxation needs no preparation)."""
        original = place.original
        if original.mode != "static" or original.is_relaxation:
            return original.mode
        goal = original.main_muscles[_goal(original, cand)]
        prepared = any(
            p.first_seq < place.first_seq
            and all(v.mode == "dynamic" and goal in v.main_muscles for v in p.variants())
            for p in self.places
        )
        return "static" if prepared else "dynamic"

    def _pose_change(self, place: _Place, cand: RecExercise) -> int:
        """0 = the starting pose of the original, 1 = of the exercise planned right before it (in
        any phase, whatever is proposed for it), 2 = another one: the group changes the pose."""
        if cand.starting_pose == place.original.starting_pose:
            return 0
        before = max(
            (p for p in self.places if p.first_seq < place.first_seq),
            key=lambda p: p.first_seq,
            default=None,
        )
        return 1 if before and cand.starting_pose == before.original.starting_pose else 2

    def _rank(self, place: _Place, factors: list[Factor], cand: RecExercise, change: int) -> tuple:
        original = place.original
        areas = [f.body_area_id for f in factors if f.kind == DISCOMFORT]
        return (
            _goal(original, cand),
            abs(cand.difficulty - min(original.difficulty, MEDIUM)),
            0 if cand.mode == self._wanted_mode(place, cand) else 1,
            -len(set(cand.main_muscles) & set(original.main_muscles)),
            0 if original.families & cand.families else 1,
            0 if cand.is_symmetric == original.is_symmetric else 1,
            self._pose_change(place, cand),
            max((cand.load_on(a) for a in areas), default=0),
            abs(change),
            cand.name,
        )

    def options(self, place: _Place, factors: list[Factor], form: str) -> list[_Option]:
        """All candidates that keep the plan rules, best first."""
        options = []
        for cand in self.library.exercises.values():
            if not self._allowed(place, factors, cand) or not self._keeps_rules(place, cand, form):
                continue
            change = self._reps_change(place, cand)
            options.append(_Option(cand, change, self._rank(place, factors, cand, change)))
        return sorted(options, key=lambda o: o.rank)

    def accept(self, place: _Place, option: _Option, form: str) -> None:
        place.candidate, place.form = option.exercise, form
        place.delta_sec = self._delta(place, option.exercise, option.reps_delta)
        self.proposed.add(option.exercise.id)


def _reason(place: _Place, option: _Option, factors: list[Factor], area_names: Mapping[int, str]) -> str:
    """Why the candidate fits: the goal, the difficulty, what gets easier, the repetitions."""
    original, cand = place.original, option.exercise
    details = [
        "same target muscle" if _goal(original, cand) == 0 else "works another of its main muscles",
        "same difficulty" if cand.difficulty == original.difficulty else "a lower difficulty",
    ]
    for f in factors:
        if f.kind == DISCOMFORT:
            load = "a lower load" if cand.load_on(f.body_area_id) else "no load"
            details.append(f"{load} on the {area_names[f.body_area_id].lower()}")
    if original.is_balance and any(f.kind != DISCOMFORT for f in factors):
        details.append("no balance needed")
    text = ", ".join(details)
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


def _warning(
    place: _Place,
    factors: list[Factor],
    form: str,
    templates: Mapping[int, str],
    area_names: Mapping[int, str],
) -> Recommendation:
    """Nothing suitable in the library: general advice instead of an exercise."""
    names = _and_list([_factor_name(f, area_names) for f in factors])
    text = templates[RULE_WARNING].format(exercise=place.original.name, factor=names)
    first, pair = place.items[0], (place.items[1] if len(place.items) > 1 else None)
    return Recommendation(
        first.id, pair.id if pair else None, RULE_WARNING, form, None, None, None, factors, text
    )


def _suggestion(
    place: _Place,
    option: _Option,
    factors: list[Factor],
    form: str,
    base: int,
    templates: Mapping[int, str],
    area_names: Mapping[int, str],
) -> Recommendation:
    rule = RULE_REPLACEMENT if form == REPLACEMENT else RULE_ALTERNATIVE
    first, pair = place.items[0], (place.items[1] if len(place.items) > 1 else None)
    return Recommendation(
        first.id,
        pair.id if pair else None,
        rule,
        form,
        option.exercise.id,
        first.reps + option.reps_delta,
        pair.reps + option.reps_delta if pair else None,
        factors,
        templates[rule].format(
            factors=factors_text(factors, base, area_names),
            candidate=option.exercise.name,
            exercise=place.original.name,
            reason=_reason(place, option, factors, area_names),
        ),
    )


def walk(
    items: list[RecItem],
    exercises: Mapping[int, RecExercise],
    edges: Iterable[Edge],
    counts: Counts,
    target_duration_min: int | None,
    templates: Mapping[int, str],
    area_names: Mapping[int, str],
    *,
    choices: Mapping[int, int] | None = None,
    fixed: Mapping[int, Fixed] | None = None,
) -> list[PlaceResult]:
    """The places that need a change, in class order (empty without check-ins).

    The keys of `choices` (plan item -> candidate) and `fixed` are the first item of a place.
    A place in `fixed` is not in the result; the rules count it at every other place."""
    if counts.checkins == 0 or not items:
        return []
    choices, fixed = choices or {}, fixed or {}
    groups = pair_groups(items, lambda i: i.exercise_id)
    places = [_Place(group, exercises[group[0].exercise_id]) for group in groups]
    base_total = sum(i.reps * exercises[i.exercise_id].unit_sec[i.side] for i in items)
    target_sec = target_duration_min * 60 if target_duration_min is not None else None
    planner = _Planner(places, _Library(exercises, edges), counts, target_sec, base_total)
    for place in places:
        if kept := fixed.get(place.items[0].id):
            change = kept.reps - place.items[0].reps
            planner.accept(place, _Option(exercises[kept.candidate_id], change, ()), kept.form)

    result = []
    for place in places:
        factors = _place_factors(place.original, counts)
        if not factors or place.items[0].id in fixed:
            continue
        form = _form(factors, counts.base)
        found = planner.options(place, factors, form)
        wanted = choices.get(place.items[0].id)
        chosen = next((n for n, o in enumerate(found) if o.exercise.id == wanted), None)
        refused = wanted if chosen is None else None
        if not found:
            warning = _warning(place, factors, form, templates, area_names)
            result.append(PlaceResult([], warning, refused))
            continue
        options = [_suggestion(place, o, factors, form, counts.base, templates, area_names) for o in found]
        planner.accept(place, found[chosen or 0], form)
        result.append(PlaceResult(options, options[chosen or 0], refused))
    return result


def recommend(
    items: list[RecItem],
    exercises: Mapping[int, RecExercise],
    edges: Iterable[Edge],
    counts: Counts,
    target_duration_min: int | None,
    templates: Mapping[int, str],
    area_names: Mapping[int, str],
) -> list[Recommendation]:
    """The recommendations of the rules, in class order (empty without check-ins)."""
    found = walk(items, exercises, edges, counts, target_duration_min, templates, area_names)
    return [place.selected for place in found]


def most_of_main_part_affected(items: list[RecItem], recommended_item_ids: set[int]) -> bool:
    """More than half of the main-part places have a recommendation: the coach sees a notice."""
    main = [g for g in pair_groups(items, lambda i: i.exercise_id) if g[0].phase == "main"]
    affected = sum(any(i.id in recommended_item_ids for i in g) for g in main)
    return bool(main) and affected * 2 > len(main)
