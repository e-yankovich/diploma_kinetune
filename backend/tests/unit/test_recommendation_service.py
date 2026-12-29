"""The recommendations in the session life cycle, with fake repositories (no database).

demo_sessions(): session 1 has 4 check-ins; the summary counts 2 people with
discomfort in the lower back (body area 1), base 4.
"""

import asyncio
from dataclasses import replace

import pytest

from app.core.errors import (
    AlreadyDecidedError,
    DecisionsExistError,
    NotFoundError,
    RecommendationsUndecidedError,
    SessionNotEditableError,
)
from app.repositories.recommendation_repository import EngineInput, FactorRow, RecommendationRow
from app.repositories.session_repository import SummaryRow
from app.schemas.recommendation import Decision
from app.schemas.session import SessionUpdate
from app.services.plan_check import CheckExercise, CheckItem
from tests.fakes import (
    COACH,
    FakeRecommendationRepository,
    card,
    demo_sessions,
    recommendation_service,
    session_service,
)
from tests.unit.test_recommendation_engine import TEMPLATES, ex, item

BACK = 1  # the lower back in demo_sessions()
ACCEPTED, DECLINED = Decision.ACCEPTED, Decision.DECLINED


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def sessions():
    return demo_sessions()


@pytest.fixture
def recs():
    bend = ex(1, "Forward bend", loads={BACK: "high"})
    seated = ex(2, "Seated bend")
    return FakeRecommendationRepository(
        data=EngineInput([item(1, 1)], None, {1: bend, 2: seated}, [], TEMPLATES)
    )


@pytest.fixture
def service(sessions, recs):
    return session_service(sessions, recs)


@pytest.fixture
def rec_service(sessions, recs):
    return recommendation_service(sessions, recs)


@pytest.fixture
def preparing(service, sessions, recs):
    """Session 1 closed with two cards (a replacement and a warning), none decided."""
    run(service.close_checkin(COACH.id, 1, 4))
    recs.rows[1] = [card(7, 1), card(8, 2, rule_id=11)]
    return recs


def test_closing_the_checkin_saves_the_recommendations_in_the_same_transaction(service, sessions, recs):
    run(service.close_checkin(COACH.id, 1, 4))
    [(session_id, found)] = recs.inserted
    assert session_id == 1 and sessions.commits == 1
    rec = found[0]
    # 2 of 4 with discomfort in the lower back: half of the base and two people -> replacement
    assert (rec.rule_id, rec.form, rec.candidate_id, rec.reps) == (10, "replacement", 2, 10)
    assert rec.explanation.startswith("2 of 4 participants (50%) reported discomfort in the lower back.")


def test_no_checkins_no_recommendations(service, sessions, recs):
    sessions.summary = SummaryRow("closed", 4, 0, 4, False, 0, 0)
    run(service.close_checkin(COACH.id, 1, 4))
    assert recs.inserted == []


def test_a_new_number_present_recalculates(service, sessions, recs):
    run(service.close_checkin(COACH.id, 1, 4))
    run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=6)))
    assert recs.deleted == [1] and len(recs.inserted) == 2


def test_the_same_number_keeps_the_recommendations_and_their_decisions(service, recs):
    run(service.close_checkin(COACH.id, 1, 4))
    run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=4)))
    assert recs.deleted == [] and len(recs.inserted) == 1


def test_the_cards_in_class_order_with_the_notice(rec_service, recs):
    recs.rows[1] = [
        RecommendationRow(
            id=7,
            rule_id=10,
            form="replacement",
            is_warning=False,
            plan_item_id=1,
            pair_plan_item_id=None,
            phase="main",
            side="both",
            seq=1,
            exercise_id=1,
            exercise_name="Forward bend",
            exercise_is_symmetric=True,
            reps_count=10,
            pair_reps_count=None,
            candidate_id=2,
            candidate_name="Seated bend",
            candidate_is_symmetric=True,
            candidate_reps_count=10,
            pair_candidate_reps_count=None,
            affected_count=2,
            explanation="text",
            explanation_source="template",
            decision=None,
            factors=[FactorRow("discomfort", BACK, "Lower back", 2)],
        )
    ]
    page = run(rec_service.list_for_session(COACH.id, 1))
    assert (page.session_id, page.base_count, page.checkin_count) == (1, 4, 4)
    assert page.most_of_main_part_affected is True  # the only main place has a card
    card = page.items[0]
    assert (card.candidate.name, card.place.exercise.name, card.decision) == (
        "Seated bend",
        "Forward bend",
        None,
    )
    assert card.factors[0].body_area_name == "Lower back"


def test_recommendations_of_another_coach_are_not_found(rec_service):
    with pytest.raises(NotFoundError):
        run(rec_service.list_for_session(99, 1))


class TestDecisions:
    def test_accept_and_decline_answer_the_whole_list(self, rec_service, preparing, sessions):
        commits = sessions.commits
        page = run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        page = run(rec_service.decide(COACH.id, 1, 8, DECLINED))  # "Skip" on a warning
        assert [c.decision for c in page.items] == ["accepted", "declined"]
        assert sessions.commits == commits + 2

    def test_one_decision_only_undo_first(self, rec_service, preparing):
        run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        with pytest.raises(AlreadyDecidedError):
            run(rec_service.decide(COACH.id, 1, 7, DECLINED))
        page = run(rec_service.undo(COACH.id, 1, 7))
        assert page.items[0].decision is None
        page = run(rec_service.decide(COACH.id, 1, 7, DECLINED))
        assert page.items[0].decision == "declined"

    def test_undo_without_a_decision_changes_nothing(self, rec_service, preparing, sessions):
        commits = sessions.commits
        run(rec_service.undo(COACH.id, 1, 7))
        assert sessions.commits == commits

    def test_unknown_recommendation_session_or_coach(self, rec_service, preparing):
        with pytest.raises(NotFoundError):
            run(rec_service.decide(COACH.id, 1, 99, ACCEPTED))
        with pytest.raises(NotFoundError):
            run(rec_service.undo(99, 1, 7))

    def test_only_while_the_session_is_closed(self, rec_service, sessions, recs):
        recs.rows[1] = [card(7, 1)]  # session 1 is still open
        with pytest.raises(SessionNotEditableError):
            run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        sessions.sessions[1] = replace(sessions.sessions[1], status="reviewed")
        with pytest.raises(SessionNotEditableError):
            run(rec_service.undo(COACH.id, 1, 7))


class TestRecalculationNeedsConfirmation:
    def test_with_decisions_the_coach_confirms(self, service, rec_service, preparing):
        run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        with pytest.raises(DecisionsExistError):
            run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=6)))
        assert preparing.deleted == []
        run(
            service.update_session(
                COACH.id, 1, SessionUpdate(participants_present=6, confirm_recalculation=True)
            )
        )
        assert preparing.deleted == [1] and preparing.decisions == {}

    def test_without_decisions_no_confirmation(self, service, preparing):
        run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=6)))
        assert preparing.deleted == [1]


def check_item(id: int, phase: str, mode: str) -> CheckItem:
    exercise = CheckExercise(id, f"Exercise {mode}", mode, 1, True, frozenset({5}), frozenset({5}))
    return CheckItem(id=id, seq=id, phase=phase, side="both", duration_sec=60, exercise=exercise)


class TestFinishPreparation:
    def test_every_recommendation_needs_a_decision(self, service, rec_service, preparing):
        run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        with pytest.raises(RecommendationsUndecidedError) as error:
            run(service.finish_preparation(COACH.id, 1, False))
        assert str(error.value) == "1 recommendation has no decision yet"

    def test_ready_when_all_are_decided_and_nothing_new(self, service, rec_service, preparing):
        run(rec_service.decide(COACH.id, 1, 7, ACCEPTED))
        run(rec_service.decide(COACH.id, 1, 8, ACCEPTED))
        result = run(service.finish_preparation(COACH.id, 1, False))
        assert (result.session.status, result.warnings) == ("reviewed", [])
        # from now on decisions, Undo and the number present are fixed
        with pytest.raises(SessionNotEditableError):
            run(rec_service.undo(COACH.id, 1, 7))
        with pytest.raises(SessionNotEditableError):
            run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=6)))
        with pytest.raises(SessionNotEditableError):
            run(service.finish_preparation(COACH.id, 1, False))

    def test_new_warnings_of_the_session_plan_need_finish_anyway(self, service, preparing):
        preparing.rows[1] = []
        # the plan already had BR1 (no cool-down): known to the coach
        preparing.plan_check = [check_item(1, "warm_up", "dynamic"), check_item(2, "main", "dynamic")]
        preparing.session_check = [check_item(1, "warm_up", "static"), check_item(2, "main", "dynamic")]
        result = run(service.finish_preparation(COACH.id, 1, False))
        assert result.session.status == "closed"
        # new: BR2 (static in the warm-up) and BR4 (no dynamic exercise before it); BR1 not repeated
        assert [(w.rule_id, w.item_ids) for w in result.warnings] == [(2, [1]), (4, [1])]
        result = run(service.finish_preparation(COACH.id, 1, True))
        assert result.session.status == "reviewed" and result.warnings

    def test_not_before_the_checkin_is_closed(self, service):
        with pytest.raises(SessionNotEditableError):
            run(service.finish_preparation(COACH.id, 1, False))

    def test_without_recommendations_at_once(self, service, sessions, recs):
        sessions.summary = SummaryRow("closed", 4, 0, 4, False, 0, 0)
        run(service.close_checkin(COACH.id, 1, 4))
        assert run(service.finish_preparation(COACH.id, 1, False)).session.status == "reviewed"
