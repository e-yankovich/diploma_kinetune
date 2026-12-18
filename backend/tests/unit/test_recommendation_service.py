"""The recommendations in the session life cycle, with fake repositories (no database).

demo_sessions(): session 1 has 4 check-ins; the summary counts 2 people with
discomfort in the lower back (body area 1), base 4.
"""

import asyncio

import pytest

from app.core.errors import NotFoundError
from app.repositories.recommendation_repository import EngineInput, FactorRow, RecommendationRow
from app.repositories.session_repository import SummaryRow
from app.schemas.session import SessionUpdate
from tests.fakes import COACH, FakeRecommendationRepository, demo_sessions, session_service
from tests.unit.test_recommendation_engine import TEMPLATES, ex, item

BACK = 1  # the lower back in demo_sessions()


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


def test_the_cards_in_class_order_with_the_notice(service, sessions, recs):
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
            reps_count=10,
            pair_reps_count=None,
            candidate_id=2,
            candidate_name="Seated bend",
            candidate_reps_count=10,
            pair_candidate_reps_count=None,
            affected_count=2,
            explanation="text",
            explanation_source="template",
            decision=None,
            factors=[FactorRow("discomfort", BACK, "Lower back", 2)],
        )
    ]
    page = run(service.recommendations(COACH.id, 1))
    assert (page.session_id, page.base_count, page.checkin_count) == (1, 4, 4)
    assert page.most_of_main_part_affected is True  # the only main place has a card
    card = page.items[0]
    assert (card.candidate.name, card.place.exercise.name, card.decision) == (
        "Seated bend",
        "Forward bend",
        None,
    )
    assert card.factors[0].body_area_name == "Lower back"


def test_recommendations_of_another_coach_are_not_found(service):
    with pytest.raises(NotFoundError):
        run(service.recommendations(99, 1))
