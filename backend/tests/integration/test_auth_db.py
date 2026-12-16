"""Coach login against a real PostgreSQL database with the test data.

Skipped unless TEST_DATABASE=1. Every test runs in one outer transaction that
is rolled back (see test_plan_builder_db.py). Test data (db/seed/test_data.sql):
all accounts have the password Test-Only-2026!; 1 admin (no coach role),
2 Laura (active coach), 3 former coach (inactive).
"""

import os
from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.core.errors import InvalidCredentialsError, UnauthorizedError
from app.core.security import issue_token
from app.models.plan import AppUser
from app.repositories.account_repository import SqlAlchemyAccountRepository
from app.services.auth_service import AuthService
from tests.integration.test_plan_builder_db import rolled_back

PASSWORD = "Test-Only-2026!"
SECRET = "d" * 40

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE") != "1", reason="needs a database (TEST_DATABASE=1)"
)


def test_login_with_the_seed_password_records_the_time_and_the_token_works():
    async def test(session):
        service = AuthService(SqlAlchemyAccountRepository(session), SECRET)
        coach, token = await service.login("LAURA@kinetune.test", PASSWORD)
        assert (coach.id, coach.email) == (2, "laura@kinetune.test")
        assert coach.password_changed_at is not None
        assert await session.scalar(select(AppUser.last_login_at).where(AppUser.id == 2)) is not None
        assert (await service.authenticate(token)).id == 2

    rolled_back(test)


@pytest.mark.parametrize("email", ["admin@kinetune.test", "former.coach@kinetune.test"])
def test_only_active_coaches_can_log_in(email):
    async def test(session):
        service = AuthService(SqlAlchemyAccountRepository(session), SECRET)
        with pytest.raises(InvalidCredentialsError):
            await service.login(email, PASSWORD)

    rolled_back(test)


def test_a_password_change_in_the_database_ends_older_sessions():
    async def test(session):
        service = AuthService(SqlAlchemyAccountRepository(session), SECRET)
        changed_at = select(AppUser.password_changed_at).where(AppUser.id == 2)
        before = await session.scalar(changed_at)
        # a new hash: the trigger sets password_changed_at = now() (migration 0006)
        await session.execute(
            text("UPDATE kinetune.app_user SET password_hash = :hash WHERE id = 2"),
            {"hash": await session.scalar(select(AppUser.password_hash).where(AppUser.id == 1))},
        )
        after = await session.scalar(changed_at)
        assert after > before
        older = issue_token(2, SECRET, after - timedelta(seconds=1))
        with pytest.raises(UnauthorizedError, match="password was changed"):
            await service.authenticate(older)
        assert (await service.authenticate(issue_token(2, SECRET, after))).id == 2

    rolled_back(test)
