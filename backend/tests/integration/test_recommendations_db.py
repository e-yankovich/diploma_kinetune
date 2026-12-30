"""Recommendations against a real PostgreSQL database with the library and the test data.

Skipped unless TEST_DATABASE=1. Every test runs in one outer transaction that
is rolled back at the end, so the test data never changes. Test data
(docs/database/test_data.md §2.3): S3 closed, plan 2, 7 check-ins (5 present),
lower back 3 of 7; S4 open, plan 3, 2 check-ins.

The checks here are the invariants of every result (the candidate comes from
the library graphs and the saved rows satisfy the database rules); the
expected answers of concrete scenarios are the validation scenarios (NFR12).
"""

import json
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.error_handlers import sqlstate
from app.core.errors import AlreadyDecidedError, DecisionsExistError, SessionNotEditableError
from app.repositories.agent_repository import SqlAlchemyAgentRepository
from app.repositories.recommendation_repository import SqlAlchemyRecommendationRepository
from app.repositories.session_repository import SqlAlchemySessionRepository
from app.schemas.recommendation import Decision
from app.schemas.session import RecommendationSet, SessionCreate, SessionUpdate
from app.services.agent_service import AgentService, work
from app.services.llm import ToolCall
from app.services.recommendation_service import RecommendationService
from app.services.session_service import SessionService
from tests.integration.test_plan_builder_db import rolled_back
from tests.integration.test_sessions_db import service_for

COACH_ID = 2

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def recommendations_for(session) -> RecommendationService:
    return RecommendationService(
        SqlAlchemyRecommendationRepository(session), SqlAlchemySessionRepository(session)
    )


async def session_with_checkins(
    session, plan_id: int, answers: list[tuple[str, bool, tuple[str, ...]]]
) -> int:
    """A new open session of the coach with anonymous answers (energy, poor sleep, body parts)."""
    service, _ = service_for(session)
    created = await service.create_session(
        COACH_ID,
        SessionCreate(plan_id=plan_id, group_name="Check", starts_at=datetime.now(UTC) + timedelta(days=2)),
    )
    for energy, poor_sleep, areas in answers:
        checkin_id = await session.scalar(
            text(
                "INSERT INTO kinetune.checkin (session_id, energy, poor_sleep, language) "
                "VALUES (:s, :e, :p, 'en') RETURNING id"
            ),
            {"s": created.id, "e": energy, "p": poor_sleep},
        )
        for code in areas:
            await session.execute(
                text(
                    "INSERT INTO kinetune.checkin_discomfort (checkin_id, body_area_id) "
                    "SELECT :c, id FROM kinetune.body_area WHERE code = :code"
                ),
                {"c": checkin_id, "code": code},
            )
    return created.id


async def assert_from_the_graphs(session, session_id: int) -> None:
    """Every candidate: active, not in the plan, never harder, a family member or a direct
    regression, a shared main muscle; asymmetric for one side; factors as DQ44 asks."""
    bad = await session.scalar(
        text(
            """
            SELECT count(*)
              FROM kinetune.recommendation r
              JOIN kinetune.session s ON s.id = r.session_id
              JOIN kinetune.plan_item pi ON pi.id = r.plan_item_id
              JOIN kinetune.exercise c ON c.id = r.candidate_exercise_id
             WHERE r.session_id = :sid
               AND (NOT c.is_active
                    OR c.id IN (SELECT exercise_id FROM kinetune.plan_item WHERE plan_id = s.plan_id)
                    OR EXISTS (SELECT 1 FROM kinetune.exercise_relation er
                                WHERE er.from_exercise_id = pi.exercise_id AND er.to_exercise_id = c.id)
                    OR NOT (EXISTS (SELECT 1 FROM kinetune.v_exercise_variation v
                                     WHERE v.exercise_id = pi.exercise_id AND v.variation_id = c.id)
                            OR EXISTS (SELECT 1 FROM kinetune.exercise_relation er
                                        WHERE er.from_exercise_id = c.id
                                          AND er.to_exercise_id = pi.exercise_id))
                    OR NOT EXISTS (SELECT 1
                                     FROM kinetune.exercise_muscle a
                                     JOIN kinetune.exercise_muscle b
                                       ON b.muscle_id = a.muscle_id AND b.is_primary
                                    WHERE a.exercise_id = pi.exercise_id AND a.is_primary
                                      AND b.exercise_id = c.id)
                    OR (pi.side <> 'both' AND c.is_symmetric))
            """
        ),
        {"sid": session_id},
    )
    assert bad == 0
    factors_wrong = await session.scalar(
        text(
            """
            SELECT count(*) FROM kinetune.recommendation r
             WHERE r.session_id = :sid
               AND r.affected_count IS DISTINCT FROM (SELECT max(f.affected_count)
                                                        FROM kinetune.recommendation_factor f
                                                       WHERE f.recommendation_id = r.id)
            """
        ),
        {"sid": session_id},
    )
    assert factors_wrong == 0


def test_closing_saves_the_recommendations_and_the_list_shows_them():
    async def test(session):
        service, _ = service_for(session)
        started = time.perf_counter()
        await service.close_checkin(COACH_ID, 4, 2)
        assert time.perf_counter() - started < 3  # NFR3: ≤ 3 s rule-only
        await assert_from_the_graphs(session, 4)

        page = await recommendations_for(session).list_for_session(COACH_ID, 4)
        assert (page.status, page.checkin_count, page.base_count) == ("closed", 2, 2)
        saved = await session.scalar(
            text("SELECT count(*) FROM kinetune.recommendation WHERE session_id = 4")
        )
        assert len(page.items) == saved
        seqs = [
            await session.scalar(
                text("SELECT seq FROM kinetune.v_plan_item WHERE plan_item_id = :id"),
                {"id": card.place.plan_item_id},
            )
            for card in page.items
        ]
        assert seqs == sorted(seqs)
        for card in page.items:
            assert card.factors and card.explanation_source == "template" and card.decision is None
            assert (card.candidate is None) == card.is_warning == (card.rule_id == 11)

    rolled_back(test)


def test_a_new_number_present_replaces_the_recommendations_and_their_decisions():
    async def test(session):
        service, _ = service_for(session)
        before = set(
            await session.scalars(text("SELECT id FROM kinetune.recommendation WHERE session_id = 3"))
        )
        # S3 has decisions: the coach confirms that they are deleted
        with pytest.raises(DecisionsExistError):
            await service.update_session(COACH_ID, 3, SessionUpdate(participants_present=6))
        await service.update_session(
            COACH_ID, 3, SessionUpdate(participants_present=6, confirm_recalculation=True)
        )
        after = set(
            await session.scalars(text("SELECT id FROM kinetune.recommendation WHERE session_id = 3"))
        )
        assert before and after and not before & after
        decisions = await session.scalar(
            text(
                "SELECT count(*) FROM kinetune.recommendation_decision d "
                "JOIN kinetune.recommendation r ON r.id = d.recommendation_id WHERE r.session_id = 3"
            )
        )
        assert decisions == 0
        await assert_from_the_graphs(session, 3)
        page = await recommendations_for(session).list_for_session(COACH_ID, 3)
        # the lower back, 3 of 7 (the check-ins are the base): alternatives on the Bow Pose items
        assert {c.place.exercise.name for c in page.items} >= {"Bow Pose – Prone – Static"}
        assert all(c.form == "alternative" for c in page.items)
        assert page.items[0].factors[0].body_area_name == "Lower back"

    rolled_back(test)


def test_decisions_undo_and_finish_preparation_on_session_3():
    async def test(session):
        service, _ = service_for(session)
        recs = recommendations_for(session)
        page = await recs.list_for_session(COACH_ID, 3)
        decided = {c.id: c.decision for c in page.items}
        assert decided == {7: "accepted", 8: None}  # test data: one undecided (DQ32)

        with pytest.raises(AlreadyDecidedError):
            await recs.decide(COACH_ID, 3, 7, Decision.DECLINED)
        page = await recs.undo(COACH_ID, 3, 7)
        assert {c.id: c.decision for c in page.items}[7] is None
        await recs.decide(COACH_ID, 3, 7, Decision.ACCEPTED)
        await recs.decide(COACH_ID, 3, 8, Decision.DECLINED)

        result = await service.finish_preparation(COACH_ID, 3, False)
        # an alternative changes no exercise of the session plan: nothing new to warn about
        assert (result.session.status, result.warnings) == ("reviewed", [])
        with pytest.raises(SessionNotEditableError):
            await recs.undo(COACH_ID, 3, 7)
        # the same refusal by the database when the service is bypassed (DQ41)
        with pytest.raises(DBAPIError) as error:
            async with session.begin_nested():
                await session.execute(
                    text("DELETE FROM kinetune.recommendation_decision WHERE recommendation_id = 7")
                )
        assert sqlstate(error.value) == "P0001"

    rolled_back(test)


@pytest.mark.parametrize("decision", [Decision.ACCEPTED, Decision.DECLINED])
def test_any_set_of_decisions_keeps_the_plan_rules(decision):
    """The candidates are valid for any decisions: accepting (or declining) every card adds no
    BR1–BR8 warning to the concrete plan, so the safety net at "Finish preparation" finds nothing.
    Plan 1 with knee discomfort for half of the group (replacements) and hips for one person."""

    async def test(session):
        service, _ = service_for(session)
        recs = recommendations_for(session)
        answers = [("normal", False, ("knee",))] * 4 + [
            ("normal", False, ("pelvis_hips",)),
            ("normal", False, ()),
        ]
        session_id = await session_with_checkins(session, 1, answers)
        await service.close_checkin(COACH_ID, session_id, 8)
        page = await recs.list_for_session(COACH_ID, session_id)
        assert any(c.form == "replacement" and c.candidate for c in page.items)
        for card in page.items:
            await recs.decide(COACH_ID, session_id, card.id, decision)
        result = await service.finish_preparation(COACH_ID, session_id, False)
        assert (result.session.status, result.warnings) == ("reviewed", [])

    rolled_back(test)


def test_class_plan_shows_every_accepted_decision():
    """The class view (US5.2) follows the decisions: an accepted replacement takes the place of
    its item (both items of a pair), an accepted alternative is listed next to the original, an
    accepted warning marks the item; declined cards change nothing."""

    async def test(session):
        service, _ = service_for(session)
        recs = recommendations_for(session)
        answers = [("low", True, ("knee",))] * 4 + [
            ("normal", False, ("pelvis_hips",)),
            ("normal", False, ()),
        ]
        session_id = await session_with_checkins(session, 1, answers)
        await service.close_checkin(COACH_ID, session_id, 8)
        cards = (await recs.list_for_session(COACH_ID, session_id)).items
        assert cards
        for card in cards:
            await recs.decide(COACH_ID, session_id, card.id, Decision.ACCEPTED)

        plan = await service.class_plan(COACH_ID, session_id)
        items = {i.plan_item_id: i for i in plan.items}
        assert len(items) == len(plan.items)  # every plan item once, in class order
        assert plan.duration_sec == sum(i.duration_sec for i in plan.items)
        for card in cards:
            places = [card.place.plan_item_id, card.place.pair_plan_item_id]
            for item_id in filter(None, places):
                item = items[item_id]
                if card.is_warning:
                    assert item.keep_in_mind
                elif card.form == "replacement":
                    assert item.exercise.id == card.candidate.id
                    assert item.replaced_exercise.id == card.place.exercise.id
                else:
                    assert card.candidate.id in [a.exercise.id for a in item.alternatives]
                    assert item.exercise.id == card.place.exercise.id
        untouched = set(items) - {
            i for c in cards for i in (c.place.plan_item_id, c.place.pair_plan_item_id) if i
        }
        for item_id in untouched:
            item = items[item_id]
            assert (item.replaced_exercise, item.alternatives, item.keep_in_mind) == (None, [], False)

    rolled_back(test)


def test_finish_class_without_checkins_and_the_automatic_completion():
    """A class without check-ins goes open -> done in one request (the status trigger allows only
    one step at a time: three updates in one transaction). A ready class is done by itself 15
    minutes after its planned end; closed and open sessions are never changed."""

    async def test(session):
        service, _ = service_for(session)
        created = await service.create_session(
            COACH_ID,
            SessionCreate(plan_id=1, group_name="Check", starts_at=datetime.now(UTC) + timedelta(days=1)),
        )
        done = await service.finish_class(COACH_ID, created.id, 5)
        assert (done.status, done.participants_present) == ("done", 5)
        assert done.checkin_closed_at is not None

        # S2 is ready (class in 30 minutes), S3 closed, S4 open (test data)
        later = SessionService(
            service._repo, service._recommendations, clock=lambda: datetime.now(UTC) + timedelta(days=3)
        )
        assert (await later.get_session(COACH_ID, 2)).status == "done"
        assert (await later.get_session(COACH_ID, 3)).status == "closed"
        assert (await later.get_session(COACH_ID, 4)).status == "open"

    rolled_back(test)


class LastAllowed:
    """A fake language model that takes the last allowed exercise at every place, so its set
    differs from the Rules set as much as possible. Its first call has characters that
    PostgreSQL cannot store as they are."""

    model = "fake"

    def start(self, instructions, tools):
        self.step = 0
        return self

    async def send(self, message):
        self.step += 1
        if self.step == 1:
            return [ToolCall("a", "no\u0000tool", {"x": "\u0000"}), ToolCall("b", "get_class_plan", {})]
        if self.step == 2:
            self.places = [i["place_id"] for i in json.loads(message[1].content)["places"] if "change" in i]
            self.chosen = []
        else:
            allowed = json.loads(message[0].content)["exercises"]
            self.chosen.append(allowed[-1]["exercise_id"] if allowed else None)
        done = [{"place_id": p, "exercise_id": e} for p, e in zip(self.places, self.chosen, strict=False)]
        if len(self.chosen) < len(self.places):
            place_id = self.places[len(self.chosen)]
            return [ToolCall("c", "get_allowed_exercises", {"place_id": place_id, "choices": done})]
        places = [p | {"explanation": "Calmer today."} for p in done]
        answer = {"places": places, "notes": ["Go slowly."], "wish_answer": "All on the mat."}
        return [ToolCall("d", "submit_set", answer)]


def test_the_ai_set_is_saved_decided_and_used_by_the_class():
    """The whole way of the AI set: the run with its log, the set from the library graphs, its own
    decisions, and the class plan made of it; the Rules set stays and changes nothing."""

    async def test(session):
        service, _ = service_for(session)
        recs = recommendations_for(session)
        sessions = SqlAlchemySessionRepository(session)
        client = LastAllowed()

        @asynccontextmanager
        async def agent():
            yield AgentService(
                SqlAlchemyAgentRepository(session),
                SqlAlchemyRecommendationRepository(session),
                sessions,
                client,
            )

        answers = [("normal", False, ("knee",))] * 4 + [("normal", False, ())] * 2
        session_id = await session_with_checkins(session, 1, answers)
        await service.close_checkin(COACH_ID, session_id, 8)
        rules = await recs.list_for_session(COACH_ID, session_id)

        async with agent() as agents:
            run_id, state = await agents.start(COACH_ID, session_id, "Stay on the mat", False)
        assert (state.run.status, state.has_set) == ("running", False)
        await work(run_id, client, agent)
        async with agent() as agents:
            state = await agents.state(COACH_ID, session_id)
        assert (state.run.status, state.has_set) == ("done", True)
        steps = [(s.tool, s.is_error) for s in state.run.steps]
        assert steps[:2] == [("notool", True), ("get_class_plan", False)]
        assert steps[-1] == ("submit_set", False)

        await assert_from_the_graphs(session, session_id)  # both sets
        ai = await recs.list_for_session(COACH_ID, session_id, RecommendationSet.AI)
        assert [c.place for c in ai.items] == [c.place for c in rules.items]
        assert any(c.same_as_rules is False for c in ai.items)
        assert {c.explanation_source for c in ai.items} == {"llm"}
        assert (ai.agent.wish_answer, ai.agent.notes) == ("All on the mat.", ["Go slowly."])

        # decided by the coach: all of the AI set; of the Rules set only one card
        await recs.decide(COACH_ID, session_id, rules.items[0].id, Decision.ACCEPTED)
        for card in ai.items:
            await recs.decide(COACH_ID, session_id, card.id, Decision.ACCEPTED)
        result = await service.finish_preparation(COACH_ID, session_id, False, RecommendationSet.AI)
        assert (result.session.status, result.warnings) == ("reviewed", [])

        plan = await service.class_plan(COACH_ID, session_id)
        used = {i.exercise.id for i in plan.items}
        for card in ai.items:
            if card.form == "replacement" and card.candidate:
                assert card.candidate.id in used

        # a second run is not possible any more
        async with agent() as agents:
            with pytest.raises(SessionNotEditableError):
                await agents.start(COACH_ID, session_id, None, False)

    rolled_back(test)
