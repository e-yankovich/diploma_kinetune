"""Recommendations against a real PostgreSQL database with the library and the test data.

Skipped unless TEST_DATABASE=1. Every test runs in one outer transaction that
is rolled back at the end, so the test data never changes. Test data
(docs/database/test_data.md §2.3): S3 closed, plan 2, 7 check-ins (5 present),
lower back 3 of 7; S4 open, plan 3, 2 check-ins.

The checks here are the invariants of every result (the candidate comes from
the library graphs and the saved rows satisfy the database rules); the
expected answers of concrete scenarios are the validation scenarios (NFR12).
"""

import os
import time

import pytest
from sqlalchemy import text

from app.schemas.session import SessionUpdate
from tests.integration.test_plan_builder_db import rolled_back
from tests.integration.test_sessions_db import service_for

COACH_ID = 2

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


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

        page = await service.recommendations(COACH_ID, 4)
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
        await service.update_session(COACH_ID, 3, SessionUpdate(participants_present=6))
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
        page = await service.recommendations(COACH_ID, 3)
        # the lower back, 3 of 7 (the check-ins are the base): alternatives on the Bow Pose items
        assert {c.place.exercise.name for c in page.items} >= {"Bow Pose – Prone – Static"}
        assert all(c.form == "alternative" for c in page.items)
        assert page.items[0].factors[0].body_area_name == "Lower back"

    rolled_back(test)
