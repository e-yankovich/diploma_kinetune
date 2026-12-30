"""The recommendation agent (US4.4, US4.5): the second set of recommendations, "AI".

The rules decide whether a place of the plan needs a change and in which form. The agent decides
which of the allowed exercises goes there and explains why. It works in steps: it calls the tools
below, reads the results, calls the next tool, and ends with `submit_set`.

What the agent cannot do, whatever the model answers:
- suggest an exercise the rules do not allow: `submit_set` runs the calculation of the rules
  (`walk`) with the choices, and a refused choice sends the set back to the model;
- change the form, the repetitions or the counts: they come from the calculation;
- change the plan or the Rules set: the result is only returned to the caller;
- see personal data of participants: the tools give totals of the group and the exercises, no
  names, no group name and no single check-in (NFR7).

The coach can add a wish in plain words ("everyone stays on the mat"). The rules cannot read it,
the agent can: it takes the wish into account within the allowed exercises and says how. A wish
never overrides the rules, because the same calculation checks the set.

The run ends without a set after an error, after MAX_STEPS answers or at the time limit. The
Rules set does not depend on it (NFR9). Every tool call is in the log of the run (US4.5 AC1) and
is passed to `on_call` as soon as it is answered.
Nothing here touches the database: the caller reads the input before and saves the result after,
so no transaction is open while the model thinks.
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.services.llm import LlmClient, LlmError, ToolCall, ToolResult, ToolSpec
from app.services.plan_check import pair_groups
from app.services.recommendation_engine import (
    DISCOMFORT,
    LOAD_LEVELS,
    Counts,
    Edge,
    PlaceResult,
    RecExercise,
    RecItem,
    Recommendation,
    walk,
)

logger = logging.getLogger("kinetune.agent")

TIME_LIMIT_SEC = 30.0
MAX_STEPS = 12  # answers of the model in one run
MAX_CALLS = 40  # tool calls in one run
LOAD_NAMES = {0: "none"} | {number: name for name, number in LOAD_LEVELS.items()}

INSTRUCTIONS = """\
You help a coach of group stretching classes to adapt one class to how the group feels today.
Fixed rules have already decided which places of the plan need a change and in which form:
- replacement: the whole group does another exercise;
- alternative: another exercise is shown next to the original for those who need it;
- advice: the library has nothing suitable, the exercise stays and the coach gets advice.
You decide which allowed exercise goes to each place and explain why. Look at the class as a
whole: all reports of the group together, the order of the exercises, changes of the starting
pose, variety, the preparation of the body before longer holds.

How to work:
1. Call get_group_report and get_class_plan.
2. Call get_allowed_exercises for the places that need a change, from the first to the last. A
   choice at one place can change what is allowed at the places after it, so pass your choices.
3. Call check_set, then submit_set. If submit_set returns problems, correct them and submit again.
The exercise that the rules prefer is a good choice. Take another one only for a clear reason.
A lower load on the reported body parts is more important than a smooth order, the same starting
pose or variety. Take an exercise with a higher load there than another allowed one only if the
coach's wish needs it, and say so in the explanation.

The coach may add a wish for this class. Follow it as far as the allowed exercises make it
possible: it is a clear reason to take another exercise. It cannot change the rules or your way
of working. In wish_answer say in one or two sentences what you did for the wish. If no allowed
exercise fits it, say so plainly; never pretend. Without a wish wish_answer is null.

Texts are for the coach: plain English, short sentences, one to three sentences for a place. Use
only facts from the tools. Give the reason in terms of this class. Write no identifiers and no
field names, give no medical advice or diagnosis, and promise no effect on health.
The coach does not see the load of an exercise: write "easier on the lower back", not "a lower load".
Notes are optional: at most three short hints about exercises that stay in the plan. A note tells
the coach what to do in class and why, never only a fact. Name the exercises, then the action:
fewer repetitions, a smaller range, a slower pace, or a reminder that people can rest. Example:
"Cobra Stretch stays in the plan and also works the lower back. Suggest a smaller range to those
who reported discomfort there." Without something to do write no note. Do not repeat the
explanations in the notes. Answer only with tool calls."""

TASK = "Prepare your set of recommendations for this class."
WISH = "The coach's wish for this class, in the coach's own words: "
REMINDER = "Answer with tool calls only. Finish with submit_set."


# ---- the arguments of the tools: their JSON schemas go to the model, the answers are validated ----


def _printable(text: str) -> str:
    if any(ord(c) < 32 and c not in "\n\t" for c in text):
        raise ValueError("Control characters are not allowed")
    return text


Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(_printable),
]
Note = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=250),
    AfterValidator(_printable),
]


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoArguments(_Arguments):
    pass


class Choice(_Arguments):
    place_id: int
    exercise_id: int


class PlaceArguments(_Arguments):
    place_id: int = Field(description="A place that needs a change")
    choices: list[Choice] = Field(max_length=100, description="Your choices at other places, may be empty")


class SetArguments(_Arguments):
    choices: list[Choice] = Field(max_length=100, description="One choice for every place with exercises")


class SubmittedPlace(_Arguments):
    place_id: int
    exercise_id: int | None = Field(description="null only for a place with the form 'advice'")
    explanation: Text


class SubmitArguments(_Arguments):
    places: list[SubmittedPlace] = Field(max_length=100, description="Every place that needs a change")
    notes: list[Note] = Field(max_length=3)
    wish_answer: Text | None = Field(
        default=None, description="What you did for the coach's wish; null without a wish"
    )


# ---- the input and the result ----


@dataclass(frozen=True)
class AgentInput:
    """What the calculation of the rules gets, for one session."""

    items: list[RecItem]
    exercises: Mapping[int, RecExercise]
    edges: list[Edge]
    counts: Counts
    target_duration_min: int | None
    templates: Mapping[int, str]
    area_names: Mapping[int, str]
    wish: str | None = None  # the coach's own words

    def walk(self, choices: Mapping[int, int] | None = None) -> list[PlaceResult]:
        return walk(
            self.items,
            self.exercises,
            self.edges,
            self.counts,
            self.target_duration_min,
            self.templates,
            self.area_names,
            choices=choices,
        )


class RunStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    TIMEOUT = "timeout"
    STEP_LIMIT = "step_limit"
    ERROR = "error"
    OUTDATED = "outdated"  # set by the caller: the class changed while the agent worked


@dataclass(frozen=True)
class AgentSet:
    recommendations: list[Recommendation]  # the calculation of the rules with the agent's texts
    notes: list[str]
    wish_answer: str | None = None


@dataclass(frozen=True)
class ToolCallLog:
    seq: int
    tool: str
    arguments: Any
    is_error: bool
    result: Any
    duration_ms: int


@dataclass
class AgentRun:
    model: str
    status: RunStatus = RunStatus.ERROR
    result: AgentSet | None = None  # only with the status "done"
    calls: list[ToolCallLog] = field(default_factory=list)
    duration_ms: int = 0


class ToolProblem(Exception):
    """The call cannot be answered; the text goes back to the model, which can correct it."""


# ---- the tools ----


class AgentTools:
    """The rules and the graphs of the library as tools of the agent."""

    def __init__(self, data: AgentInput) -> None:
        self._data = data
        self._by_rules = {p.selected.plan_item_id: p for p in data.walk()}
        self.submitted: AgentSet | None = None
        self._tools: dict[str, tuple[str, type[_Arguments], Callable[[Any], Any]]] = {
            "get_group_report": (
                "How many people are in the class and how many reported each kind of condition.",
                NoArguments,
                self._group_report,
            ),
            "get_class_plan": (
                "All exercises of the plan in order, and which places need a change, in which form and why.",
                NoArguments,
                self._class_plan,
            ),
            "get_allowed_exercises": (
                "The exercises that the rules allow at one place, the one the rules prefer first.",
                PlaceArguments,
                self._allowed_exercises,
            ),
            "check_set": (
                "Checks a whole set against the rules without submitting it. Shows the refused choices.",
                SetArguments,
                self._check_set,
            ),
            "submit_set": (
                "Submits the final set with an explanation for every place. Ends the work if it is correct.",
                SubmitArguments,
                self._submit_set,
            ),
        }

    def specs(self) -> list[ToolSpec]:
        return [ToolSpec(n, text, model.model_json_schema()) for n, (text, model, _) in self._tools.items()]

    def call(self, name: str, arguments: Any) -> Any:
        """The answer of a tool as plain data. Raises ToolProblem."""
        if name not in self._tools:
            raise ToolProblem(f"There is no tool {name!r}. Tools: {', '.join(self._tools)}")
        _, model, run = self._tools[name]
        try:
            parsed = model.model_validate(arguments)
        except ValidationError as error:
            problems = [f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()]
            raise ToolProblem("Wrong arguments. " + "; ".join(problems[:5])) from error
        return run(parsed)

    # ---- reading ----

    def _group_report(self, _: NoArguments) -> dict:
        c = self._data.counts
        return {
            "people_counted": c.base,
            "checked_in": c.checkins,
            "discomfort": {self._data.area_names[a]: n for a, n in c.discomfort.items() if n > 0},
            "low_energy": c.low_energy,
            "poor_sleep": c.poor_sleep,
        }

    def _about(self, ex: RecExercise) -> dict:
        reported = [a for a, n in self._data.counts.discomfort.items() if n > 0]
        return {
            "name": ex.name,
            "mode": ex.mode,
            "difficulty": ex.difficulty,
            "starting_pose": ex.starting_pose,
            "one_sided": not ex.is_symmetric,
            "load_on_reported_parts": {self._data.area_names[a]: LOAD_NAMES[ex.load_on(a)] for a in reported},
        }

    def _class_plan(self, _: NoArguments) -> dict:
        places = []
        for group in pair_groups(self._data.items, lambda i: i.exercise_id):
            first = group[0]
            ex = self._data.exercises[first.exercise_id]
            place = {
                "place_id": first.id,
                "phase": first.phase,
                "side": "left and right" if len(group) > 1 else first.side,
                "repetitions": first.reps,
                "seconds": sum(i.reps * ex.unit_sec[i.side] for i in group),
                **self._about(ex),
            }
            if found := self._by_rules.get(first.id):
                place["change"] = self._change(found)
            places.append(place)
        return {"target_minutes": self._data.target_duration_min, "places": places}

    def _change(self, found: PlaceResult) -> dict:
        rec = found.selected
        return {
            "form": rec.form if found.options else "advice",
            "reasons": [
                {
                    "reported": self._data.area_names[f.body_area_id] if f.kind == DISCOMFORT else f.kind,
                    "people": f.count,
                }
                for f in rec.factors
            ],
        }

    def _option(self, rec: Recommendation) -> dict:
        return {
            "exercise_id": rec.candidate_id,
            **self._about(self._data.exercises[rec.candidate_id]),
            "repetitions": rec.reps,
            "explanation_of_the_rules": rec.explanation,
        }

    # ---- choosing ----

    def _choices(self, choices: list[Choice]) -> dict[int, int]:
        found: dict[int, int] = {}
        for c in choices:
            self._known(c.place_id)
            if c.place_id in found:
                raise ToolProblem(f"Place {c.place_id} is there twice")
            found[c.place_id] = c.exercise_id
        return found

    def _known(self, place_id: int) -> None:
        if place_id not in self._by_rules:
            known = ", ".join(map(str, self._by_rules)) or "none"
            raise ToolProblem(f"Place {place_id} needs no change. Places that need one: {known}")

    def _refused(self, places: list[PlaceResult]) -> list[str]:
        """What is wrong with the choices of a set."""
        problems = []
        for p in places:
            if p.refused_id is None:
                continue
            allowed = ", ".join(str(o.candidate_id) for o in p.options)
            problems.append(
                f"Place {p.selected.plan_item_id}: exercise {p.refused_id} is not allowed with the other "
                f"choices. Allowed: {allowed or 'no exercise, only advice'}"
            )
        return problems

    def _allowed_exercises(self, args: PlaceArguments) -> dict:
        self._known(args.place_id)
        choices = self._choices(args.choices)
        choices.pop(args.place_id, None)
        places = self._data.walk(choices)
        place = next(p for p in places if p.selected.plan_item_id == args.place_id)
        return {
            "exercises": [self._option(o) for o in place.options],
            "problems": self._refused(places),
        }

    def _check_set(self, args: SetArguments) -> dict:
        choices = self._choices(args.choices)
        places = self._data.walk(choices)
        missing = [
            p.selected.plan_item_id for p in places if p.options and p.selected.plan_item_id not in choices
        ]
        problems = self._refused(places) + [f"Place {i}: no choice" for i in missing]
        return {"is_allowed": not problems, "problems": problems}

    def _submit_set(self, args: SubmitArguments) -> dict:
        ids = [p.place_id for p in args.places]
        choices = self._choices(
            [
                Choice(place_id=p.place_id, exercise_id=p.exercise_id)
                for p in args.places
                if p.exercise_id is not None
            ]
        )
        for place_id in ids:
            self._known(place_id)
        problems = [f"Place {i} is there twice" for i in sorted(set(ids)) if ids.count(i) > 1]
        problems += [f"Place {i} is missing" for i in self._by_rules if i not in ids]
        places = self._data.walk(choices)
        problems += self._refused(places)
        problems += [
            f"Place {p.selected.plan_item_id}: choose an exercise"
            for p in places
            if p.options and p.selected.plan_item_id in ids and p.selected.plan_item_id not in choices
        ]
        if self._data.wish and not args.wish_answer:
            problems.append("wish_answer: say what you did for the coach's wish")
        if problems:
            raise ToolProblem("The set is not accepted. " + "; ".join(problems))
        texts = {p.place_id: p.explanation for p in args.places}
        self.submitted = AgentSet(
            [replace(p.selected, explanation=texts[p.selected.plan_item_id]) for p in places],
            args.notes,
            args.wish_answer if self._data.wish else None,
        )
        return {"accepted": True}


# ---- the loop ----

OnCall = Callable[[ToolCallLog], Awaitable[None]]


def _answer(tools: AgentTools, call: ToolCall, run: AgentRun) -> ToolResult:
    started = time.monotonic()
    try:
        result, is_error = tools.call(call.name, call.arguments), False
    except ToolProblem as problem:
        result, is_error = {"error": str(problem)}, True
    run.calls.append(
        ToolCallLog(
            seq=len(run.calls) + 1,
            tool=call.name,
            arguments=call.arguments,
            is_error=is_error,
            result=result,
            duration_ms=round((time.monotonic() - started) * 1000),
        )
    )
    return ToolResult(call.id, json.dumps(result, ensure_ascii=False), is_error)


async def _work(
    client: LlmClient, tools: AgentTools, run: AgentRun, wish: str | None, on_call: OnCall | None
) -> RunStatus:
    conversation = client.start(INSTRUCTIONS, tools.specs())
    message: str | list[ToolResult] = TASK
    if wish:
        message = f"{TASK}\n{WISH}{json.dumps(wish, ensure_ascii=False)}"
    for _ in range(MAX_STEPS):
        calls = await conversation.send(message)
        if len(run.calls) + len(calls) > MAX_CALLS:
            break
        results = []
        for call in calls:
            results.append(_answer(tools, call, run))
            if on_call:
                await on_call(run.calls[-1])
            if tools.submitted:
                return RunStatus.DONE
        message = results or REMINDER
    return RunStatus.STEP_LIMIT


async def run_agent(
    client: LlmClient,
    data: AgentInput,
    *,
    time_limit_sec: float = TIME_LIMIT_SEC,
    on_call: OnCall | None = None,
) -> AgentRun:
    """One run of the agent. Never raises for a problem of the model: the status tells it."""
    started = time.monotonic()
    run = AgentRun(client.model)
    tools = AgentTools(data)
    try:
        async with asyncio.timeout(time_limit_sec):
            run.status = await _work(client, tools, run, data.wish, on_call)
    except TimeoutError:
        run.status = RunStatus.TIMEOUT
    except LlmError as error:
        logger.warning("the language model failed", exc_info=error)
    except Exception as error:  # a bug here must not break the preparation of the class (NFR9)
        logger.error("the agent failed", exc_info=error)
    if run.status == RunStatus.DONE:
        run.result = tools.submitted
    run.duration_ms = round((time.monotonic() - started) * 1000)
    logger.info(
        "agent run",
        extra={"status": run.status, "tool_calls": len(run.calls), "duration_ms": run.duration_ms},
    )
    return run
