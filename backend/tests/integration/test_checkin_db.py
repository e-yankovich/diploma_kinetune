"""The public check-in against PostgreSQL with the test data (each test rolled back).

Skipped unless TEST_DATABASE=1. Test data: session 4 is open with 2 check-ins,
session 3 is closed (docs/database/test_data.md §2.3).
"""

import os

import pytest
from sqlalchemy import select, text

from app.core.errors import CheckinClosedError, CheckinFullError
from app.models.session import MAX_CHECKINS, TrainingSession
from app.repositories.checkin_repository import SqlAlchemyCheckinRepository
from app.repositories.session_repository import SqlAlchemySessionRepository
from app.schemas.checkin import CheckinCreate
from app.services.checkin_service import CheckinService
from app.services.session_service import SessionService
from tests.integration.test_plan_builder_db import rolled_back

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


async def token_of(session, session_id: int) -> str:
    return await session.scalar(select(TrainingSession.checkin_token).where(TrainingSession.id == session_id))


def test_form_answers_and_the_coach_summary():
    async def test(session):
        service = CheckinService(SqlAlchemyCheckinRepository(session))
        token = await token_of(session, 4)
        form = await service.get_form(token)
        assert (form.status, form.coach_name) == ("open", "Laura (demo coach)")
        in_form = await session.scalar(text("SELECT count(*) FROM kinetune.body_area WHERE is_in_checkin"))
        assert len(form.body_areas) == in_form and all(a.name_ru for a in form.body_areas)
        knee = next(a.id for a in form.body_areas if a.code == "knee")

        await service.submit(
            token, CheckinCreate(energy="low", poor_sleep=True, discomfort=[knee], language="ru")
        )
        summary = await SessionService(SqlAlchemySessionRepository(session)).checkin_summary(2, 4)
        assert summary.checkin_count == 3
        assert next(d.count for d in summary.discomfort if d.code == "knee") >= 1

        closed = await token_of(session, 3)
        assert (await service.get_form(closed)).status == "closed"
        with pytest.raises(CheckinClosedError):
            await service.submit(closed, CheckinCreate(energy="low", poor_sleep=False, language="en"))

    rolled_back(test)


def test_the_limit_of_30_answers():
    async def test(session):
        service = CheckinService(SqlAlchemyCheckinRepository(session))
        token = await token_of(session, 4)
        answer = CheckinCreate(energy="normal", poor_sleep=False, language="en")
        for _ in range(MAX_CHECKINS - 2):  # session 4 already has 2
            await service.submit(token, answer)
        assert (await service.get_form(token)).status == "closed"
        with pytest.raises(CheckinFullError):
            await service.submit(token, answer)

    rolled_back(test)
