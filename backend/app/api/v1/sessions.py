"""Session endpoints (US3.1–US3.5, US4.2, US5.1, US5.2). Coach only: every operation needs the current coach.

A session is one class that uses one ready plan. The participant link
/c/{checkin_token} works from the creation of the session until the coach
closes the check-in (decided 15 Dec 2026). The coach sees only counts of the
check-ins, never a single answer (US3.4, LR1).
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.auth import CurrentCoach, RateLimitsDep
from app.api.deps import AgentLauncherDep, AgentServiceDep, RecommendationServiceDep, SessionServiceDep
from app.api.pagination import PageParamsDep
from app.core.errors import TooManyRequestsError
from app.schemas.errors import COACH_ONLY, CONFLICT, NOT_FOUND, UNAVAILABLE, VALIDATION
from app.schemas.pagination import Page
from app.schemas.recommendation import AgentStart, AgentState, DecisionCreate, SessionRecommendations
from app.schemas.session import (
    CheckinCount,
    CheckinSummary,
    ClassFinish,
    PreparationFinish,
    PreparationFinishResult,
    RecommendationSet,
    SessionClassPlan,
    SessionClose,
    SessionCreate,
    SessionDetail,
    SessionScope,
    SessionSummary,
    SessionUpdate,
)

router = APIRouter(tags=["Sessions"], responses={**COACH_ONLY, **VALIDATION, **UNAVAILABLE})

SessionId = Annotated[int, Path(gt=0)]


@router.get(
    "/sessions",
    response_model=Page[SessionSummary],
    summary="List the coach's sessions (paginated)",
    description="`upcoming` (default): sessions not done whose planned end is still ahead, soonest "
    "first; the first one is the next session. `past`: done sessions and sessions whose planned end "
    "has passed, latest first. `display_status` is calculated: scheduled, checkin_open (open, "
    "today), checkin_closed, ready, completed, not_completed (open or closed after the planned end).",
)
async def list_sessions(
    coach: CurrentCoach,
    service: SessionServiceDep,
    page: PageParamsDep,
    scope: SessionScope = SessionScope.UPCOMING,
) -> Page[SessionSummary]:
    return await service.list_sessions(coach.id, scope, page)


@router.get(
    "/sessions/groups",
    response_model=list[str],
    summary="Group names of earlier sessions",
    description="Suggestions for the group field: the coach's group names, the most recently used "
    "first, at most 10. The group stays free text.",
)
async def group_names(
    coach: CurrentCoach,
    service: SessionServiceDep,
    q: Annotated[str | None, Query(min_length=1, max_length=80, description="Part of the name")] = None,
) -> list[str]:
    return await service.group_names(coach.id, q)


@router.post(
    "/sessions",
    response_model=SessionDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a session",
    description="Needs a ready plan of the coach (409 `plan_not_ready` for a draft; locked plans "
    "can be used). The date must not be in the past (studio time zone Europe/Vilnius) and at most "
    "a year ahead. The check-in link works at once.",
    responses=CONFLICT,
)
async def create_session(
    coach: CurrentCoach, service: SessionServiceDep, data: SessionCreate, response: Response
) -> SessionDetail:
    session = await service.create_session(coach.id, data)
    response.headers["Location"] = f"/api/v1/sessions/{session.id}"
    return session


@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetail,
    summary="Get one session",
    description="With the plan facts, the number of check-ins and the check-in token. A session of "
    "another coach answers 404.",
    responses=NOT_FOUND,
)
async def get_session(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId
) -> SessionDetail:
    return await service.get_session(coach.id, session_id)


@router.patch(
    "/sessions/{session_id}",
    response_model=SessionDetail,
    summary="Change a session",
    description="Only the fields sent change. Plan, group and start only while the check-in is open "
    "(409 `session_not_editable`); after the first check-in the date is fixed and the time can move "
    "within the same day (409 `session_date_fixed`). A new plan must be ready. "
    "`participants_present` only after the check-in is closed and before the preparation is "
    "finished; a new number recalculates all recommendations. If the coach has decided any of them, "
    "the decisions would be deleted: 409 `decisions_exist` unless `confirm_recalculation` is true.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def update_session(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId, data: SessionUpdate
) -> SessionDetail:
    return await service.update_session(coach.id, session_id, data)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a session",
    description="Only while the check-in is open and nobody has checked in (409 "
    "`session_has_checkins` or `session_not_editable`): later the session is class history.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def delete_session(coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId) -> Response:
    await service.delete_session(coach.id, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sessions/{session_id}/close",
    response_model=SessionDetail,
    summary="Close the check-in",
    description="open -> closed with the number of participants present (1–200). Fewer than the "
    "check-ins is allowed: the shares are then counted from the check-ins (see the summary). The "
    "plan must be ready (409 `plan_not_ready`); a closed check-in answers 409 `checkin_closed`. "
    "From now on the plan is locked. The recommendations (BR9–BR11) are calculated in the same "
    "transaction; read them with `GET /sessions/{session_id}/recommendations`.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def close_checkin(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId, data: SessionClose
) -> SessionDetail:
    return await service.close_checkin(coach.id, session_id, data.participants_present)


@router.get(
    "/sessions/{session_id}/checkins/count",
    response_model=CheckinCount,
    summary="Number of check-ins (live counter)",
    description="Only the number and the session status. The coach's screen polls it every 5 s "
    "while the check-in is open (polling, not SSE: see the API docs).",
    responses=NOT_FOUND,
)
async def checkin_count(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId
) -> CheckinCount:
    return await service.checkin_count(coach.id, session_id)


@router.get(
    "/sessions/{session_id}/checkins/summary",
    response_model=CheckinSummary,
    summary="Aggregated check-in answers",
    description="Counts per answer (low energy, poor sleep, discomfort per body part) and the base "
    "the shares are counted from. Never a single check-in (US3.4).",
    responses=NOT_FOUND,
)
async def checkin_summary(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId
) -> CheckinSummary:
    return await service.checkin_summary(coach.id, session_id)


@router.get(
    "/sessions/{session_id}/recommendations",
    response_model=SessionRecommendations,
    summary="Recommendations of the session",
    description="Calculated when the check-in is closed, and again when the number of participants "
    "present changes (the old ones and their decisions are then deleted). In class order, at most "
    "one per place of the plan (an item or a left/right pair), so the list is not paginated. Empty "
    "while the check-in is open and when there were no check-ins. `rule_id` 9 = alternative, 10 = "
    "replacement, 11 = warning without a candidate. Candidates come only from the library and keep "
    "the plan rules for any set of decisions. `set=ai` gives the set of the agent: the same places, "
    "the exercise and the text chosen by the agent, and how it differs from the Rules set; 404 when "
    "the session has none.",
    responses=NOT_FOUND,
)
async def recommendations(
    coach: CurrentCoach,
    service: RecommendationServiceDep,
    session_id: SessionId,
    which: Annotated[
        RecommendationSet, Query(alias="set", description="Which set; they are never mixed")
    ] = RecommendationSet.RULES,
) -> SessionRecommendations:
    return await service.list_for_session(coach.id, session_id, which)


@router.get(
    "/sessions/{session_id}/agent",
    response_model=AgentState,
    summary="State of the recommendation agent",
    description="Whether AI recommendations are available, whether the session has an AI set, and the "
    "latest run with its steps. The coach's screen polls it every 2 s while a run is `running`.",
    responses=NOT_FOUND,
)
async def agent_state(coach: CurrentCoach, service: AgentServiceDep, session_id: SessionId) -> AgentState:
    return await service.state(coach.id, session_id)


@router.post(
    "/sessions/{session_id}/agent",
    response_model=AgentState,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ask the agent for its set of recommendations",
    description="Starts a run in the background (at most 30 s) and answers at once; follow it with "
    "`GET /sessions/{session_id}/agent`. The agent chooses only among the exercises the rules allow. "
    "The Rules set stays as it is, whatever happens. A new set replaces the earlier AI set: if the "
    "coach has decided on it, 409 `decisions_exist` unless `confirm_replace` is true. Other 409: "
    "`session_not_editable`, `nothing_to_recommend`, `agent_running`. 429 after 10 runs in an hour. "
    "503 `ai_unavailable`: no language model is configured.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def start_agent(
    coach: CurrentCoach,
    service: AgentServiceDep,
    launch: AgentLauncherDep,
    limits: RateLimitsDep,
    session_id: SessionId,
    data: AgentStart,
) -> AgentState:
    key = f"coach:{coach.id}"
    if wait := limits.agent.retry_after(key):
        raise TooManyRequestsError("Too many AI requests; try again later", wait)
    run_id, state = await service.start(coach.id, session_id, data.wish, data.confirm_replace)
    limits.agent.hit(key)  # only runs that start count
    launch(run_id)
    return state


RecommendationId = Annotated[int, Path(gt=0)]


@router.post(
    "/sessions/{session_id}/recommendations/{recommendation_id}/decision",
    response_model=SessionRecommendations,
    summary="Accept or decline a recommendation",
    description='One decision per recommendation, warnings too (`accepted` = "Remind in class", '
    '`declined` = "Skip"), only while the session is `closed` (else 409 '
    "`session_not_editable`). A second decision answers 409 `already_decided`: undo the first one. "
    "The answer is the whole list, as after any change. The plan never changes: an accepted "
    "replacement or alternative changes only the concrete plan of this session.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def decide(
    coach: CurrentCoach,
    service: RecommendationServiceDep,
    session_id: SessionId,
    recommendation_id: RecommendationId,
    data: DecisionCreate,
) -> SessionRecommendations:
    return await service.decide(coach.id, session_id, recommendation_id, data.decision)


@router.delete(
    "/sessions/{session_id}/recommendations/{recommendation_id}/decision",
    response_model=SessionRecommendations,
    summary="Undo a decision",
    description="Deletes the decision: the recommendation is undecided again. Only while the session "
    'is `closed`; from "Finish preparation" on decisions are final (409 `session_not_editable`). '
    "Without a decision nothing changes. Answers the whole list.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def undo(
    coach: CurrentCoach,
    service: RecommendationServiceDep,
    session_id: SessionId,
    recommendation_id: RecommendationId,
) -> SessionRecommendations:
    return await service.undo(coach.id, session_id, recommendation_id)


@router.post(
    "/sessions/{session_id}/finish-preparation",
    response_model=PreparationFinishResult,
    summary="Finish preparation (the class starts)",
    description="closed -> reviewed with one set of recommendations (`recommendation_set`: rules or "
    "ai; 409 `ai_set_missing`). Every recommendation of this set needs a decision (409 "
    "`recommendations_undecided`); the other set does not count. Then the "
    "concrete plan of the session is checked by BR1–BR8 once "
    "more; `warnings` lists what the plan itself did not have. With new warnings the session stays "
    '`closed` until the request is sent with `confirm_warnings: true` ("Finish anyway"). From '
    "now on the decisions and the number of participants present are fixed.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def finish_preparation(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId, data: PreparationFinish
) -> PreparationFinishResult:
    return await service.finish_preparation(
        coach.id, session_id, data.confirm_warnings, data.recommendation_set
    )


@router.get(
    "/sessions/{session_id}/plan",
    response_model=SessionClassPlan,
    summary="The plan of the class (class view)",
    description="The plan items in class order with the coach's decisions: an accepted replacement "
    "takes the place of the original (`replaced_exercise` names the original), accepted alternatives "
    "are listed next to the original, an accepted warning sets `keep_in_mind` (fewer repetitions, a "
    "smaller amplitude, a slower pace). Any session status; before the check-in is closed it is the "
    "plan itself. No participant data (US5.2).",
    responses=NOT_FOUND,
)
async def class_plan(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId
) -> SessionClassPlan:
    return await service.class_plan(coach.id, session_id)


@router.post(
    "/sessions/{session_id}/finish",
    response_model=SessionDetail,
    summary="Finish the class",
    description="reviewed -> done; cannot be undone. Without this request a ready class is completed "
    "by itself 15 minutes after its planned end (applied when the sessions are read). A class without "
    "check-ins that is still open needs `participants_present` and goes open -> closed -> reviewed -> "
    "done at once. 409 `session_not_editable`: the check-in is open with check-ins, the preparation is "
    "not finished, or the class is already completed. 422: `participants_present` missing for an open "
    "class, or sent for a class that already has the number.",
    responses={**NOT_FOUND, **CONFLICT},
)
async def finish_class(
    coach: CurrentCoach, service: SessionServiceDep, session_id: SessionId, data: ClassFinish
) -> SessionDetail:
    return await service.finish_class(coach.id, session_id, data.participants_present)
