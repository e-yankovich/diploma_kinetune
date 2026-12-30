"""The AI set in the preparation of a class: start, background work, saving, and the choice of the
set, with fake repositories and a fake language model (no database, no network)."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta

import pytest

from app.core.errors import (
    AgentRunningError,
    AiDecisionsExistError,
    AiSetMissingError,
    AiUnavailableError,
    NotFoundError,
    NothingToRecommendError,
    RecommendationsUndecidedError,
    SessionNotEditableError,
)
from app.repositories.recommendation_repository import AgentAnswerRow, EngineInput
from app.schemas.recommendation import Decision
from app.schemas.session import RecommendationSet, SessionUpdate
from app.services.agent_service import GIVE_UP_AFTER, AgentService, work
from app.services.llm import LlmError
from tests.fakes import (
    COACH,
    NOW,
    FakeAgentRepository,
    FakeRecommendationRepository,
    card,
    demo_sessions,
    recommendation_service,
    session_service,
)
from tests.unit.test_recommendation_agent import FakeModel, place, submit
from tests.unit.test_recommendation_engine import TEMPLATES, ex, item

AI = RecommendationSet.AI
BACK = 1  # the lower back in demo_sessions()


def run(coro):
    return asyncio.run(coro)


class Class:
    """Session 1 with a closed check-in: 2 of 4 people report the lower back, exercise 1 loads it."""

    def __init__(self) -> None:
        self.sessions = demo_sessions()
        library = {
            1: ex(1, "Forward bend", loads={BACK: "high"}),
            2: ex(2, "A bend"),
            3: ex(3, "B bend"),
        }
        self.recs = FakeRecommendationRepository(data=EngineInput([item(1, 1)], None, library, [], TEMPLATES))
        self.runs = FakeAgentRepository(self.sessions)
        self.model = FakeModel([submit(place(1, 3, "Calmer today."), notes=("Go slowly.",))])
        self.now = NOW
        self.preparation = session_service(self.sessions, self.recs)
        run(self.preparation.close_checkin(COACH.id, 1, 4))
        self.recs.rows[1] = [card(7, 1)]

    def service(self, model="default") -> AgentService:
        client = self.model if model == "default" else model
        return AgentService(self.runs, self.recs, self.sessions, client, clock=lambda: self.now)

    def start(self, wish=None, confirm=False) -> int:
        return run(self.service().start(COACH.id, 1, wish, confirm))[0]

    def work(self, run_id: int) -> None:
        @asynccontextmanager
        async def open_service():
            yield self.service()

        run(work(run_id, self.model, open_service))

    def state(self):
        return run(self.service().state(COACH.id, 1))


@pytest.fixture
def lesson() -> Class:
    return Class()


class TestStart:
    def test_the_run_is_saved_before_the_model_is_asked(self, lesson):
        lesson.start("Stay on the mat")
        state = lesson.state()
        assert (state.run.status, state.run.wish, state.has_set) == ("running", "Stay on the mat", False)
        assert lesson.sessions.commits == 2  # the closed check-in and the run

    def test_without_a_language_model(self, lesson):
        with pytest.raises(AiUnavailableError):
            run(lesson.service(model=None).start(COACH.id, 1, None, False))
        assert run(lesson.service(model=None).state(COACH.id, 1)).is_available is False

    def test_only_while_the_class_is_prepared(self, lesson):
        for status in ("open", "reviewed", "done"):
            lesson.sessions.sessions[1] = replace(lesson.sessions.sessions[1], status=status)
            with pytest.raises(SessionNotEditableError):
                lesson.start()

    def test_an_unknown_session(self, lesson):
        with pytest.raises(NotFoundError):
            run(lesson.service().start(COACH.id, 999, None, False))
        with pytest.raises(NotFoundError):
            run(lesson.service().state(COACH.id, 999))

    def test_nothing_to_choose(self, lesson):
        lesson.recs.rows[1] = []
        with pytest.raises(NothingToRecommendError):
            lesson.start()

    def test_one_run_at_a_time_but_a_lost_one_is_given_up(self, lesson):
        lesson.start()
        with pytest.raises(AgentRunningError):
            lesson.start()
        lesson.now = NOW + GIVE_UP_AFTER + timedelta(seconds=1)
        assert lesson.state().run.status == "error"
        assert lesson.start() == 2
        assert lesson.runs.runs[1].status == "error"

    def test_decisions_on_the_ai_set_are_replaced_only_after_a_yes(self, lesson):
        lesson.recs.ai_rows[1] = [card(20, 1)]
        lesson.recs.decisions = {7: "accepted"}
        lesson.start()  # decisions on the Rules set do not matter
        run(lesson.runs.finish_run(1, "error"))
        lesson.recs.decisions[20] = "accepted"
        with pytest.raises(AiDecisionsExistError):
            lesson.start()
        assert lesson.start(confirm=True) == 2


class TestWork:
    def test_the_set_is_saved_with_its_run_and_the_rules_stay(self, lesson):
        lesson.model.script[0][0][1]["wish_answer"] = "It is on the mat."
        lesson.recs.ai_rows[1] = [card(20, 1)]
        run_id = lesson.start("Stay on the mat")
        lesson.work(run_id)
        [(session_id, [rec], saved_run)] = lesson.recs.ai_inserted
        assert (session_id, saved_run) == (1, run_id)
        assert (rec.candidate_id, rec.explanation) == (3, "Calmer today.")
        assert 1 not in lesson.recs.ai_rows  # the earlier AI set is replaced
        assert [r.id for r in lesson.recs.rows[1]] == [7]
        assert lesson.runs.notes[run_id] == ["Go slowly."]
        assert lesson.runs.wish_answers[run_id] == "It is on the mat."
        state = lesson.state().run
        assert (state.status, [s.tool for s in state.steps]) == ("done", ["submit_set"])

    def test_a_failure_keeps_the_earlier_set(self, lesson):
        lesson.recs.ai_rows[1] = [card(20, 1)]
        lesson.model.script = [LlmError("down")]
        lesson.work(lesson.start())
        assert lesson.state().run.status == "error"
        assert lesson.recs.ai_inserted == [] and lesson.recs.ai_rows[1]

    @pytest.mark.parametrize("change", [{"participants_present": 6}, {"status": "reviewed"}])
    def test_a_class_changed_meanwhile_gets_no_set(self, lesson, change):
        run_id = lesson.start()
        send = lesson.model.send

        async def send_after_the_change(message):
            lesson.sessions.sessions[1] = replace(lesson.sessions.sessions[1], **change)
            return await send(message)

        lesson.model.send = send_after_the_change
        lesson.work(run_id)
        assert lesson.state().run.status == "outdated" and lesson.recs.ai_inserted == []

    def test_a_run_given_up_meanwhile_saves_nothing(self, lesson):
        run_id = lesson.start()
        send = lesson.model.send

        async def send_after_giving_up(message):
            await lesson.runs.finish_run(run_id, "error")
            return await send(message)

        lesson.model.send = send_after_giving_up
        lesson.work(run_id)
        assert lesson.state().run.status == "error" and lesson.recs.ai_inserted == []

    def test_a_database_error_is_logged_and_raises_nothing(self, lesson, caplog):
        run_id = lesson.start()

        async def broken(*args):
            raise RuntimeError("no connection")

        lesson.runs.finish_run = broken
        lesson.work(run_id)
        assert "could not be saved" in caplog.text


class TestTwoSets:
    @pytest.fixture
    def both(self, lesson):
        other = replace(card(20, 1), candidate_id=3, candidate_name="B bend", explanation_source="llm")
        lesson.recs.ai_rows[1] = [other, card(21, 2, rule_id=11)]
        lesson.recs.rows[1] = [card(7, 1), card(8, 2, rule_id=11)]
        lesson.recs.answer = AgentAnswerRow("Stay on the mat", "Done.", ["Go slowly."])
        return lesson

    def test_the_ai_list_shows_the_difference_and_the_answer(self, both):
        page = run(recommendation_service(both.sessions, both.recs).list_for_session(COACH.id, 1, AI))
        first, warning = page.items
        assert (page.set, first.same_as_rules, first.rules_candidate.id) == ("ai", False, 2)
        assert (warning.same_as_rules, warning.rules_candidate) == (True, None)
        assert (page.agent.wish_answer, page.agent.notes) == ("Done.", ["Go slowly."])

    def test_the_rules_list_does_not_speak_about_the_agent(self, both):
        page = run(recommendation_service(both.sessions, both.recs).list_for_session(COACH.id, 1))
        assert (page.set, page.agent) == ("rules", None)
        assert [(c.id, c.same_as_rules) for c in page.items] == [(7, None), (8, None)]

    def test_no_ai_set(self, lesson):
        with pytest.raises(NotFoundError):
            run(recommendation_service(lesson.sessions, lesson.recs).list_for_session(COACH.id, 1, AI))
        with pytest.raises(AiSetMissingError):
            run(lesson.preparation.finish_preparation(COACH.id, 1, False, AI))

    def test_a_decision_answers_with_its_own_set(self, both):
        service = recommendation_service(both.sessions, both.recs)
        assert run(service.decide(COACH.id, 1, 20, Decision.ACCEPTED)).set == "ai"
        assert run(service.undo(COACH.id, 1, 20)).set == "ai"
        assert run(service.decide(COACH.id, 1, 7, Decision.ACCEPTED)).set == "rules"

    def test_only_the_chosen_set_needs_decisions(self, both):
        both.recs.decisions = {20: "accepted", 21: "accepted"}
        with pytest.raises(RecommendationsUndecidedError):
            run(both.preparation.finish_preparation(COACH.id, 1, False))
        done = run(both.preparation.finish_preparation(COACH.id, 1, False, AI))
        assert (done.session.status, both.sessions.used_set[1]) == ("reviewed", "ai")

    def test_a_new_number_present_deletes_both_sets(self, both):
        run(both.preparation.update_session(COACH.id, 1, SessionUpdate(participants_present=6)))
        assert 1 not in both.recs.ai_rows and 1 not in both.recs.rows
