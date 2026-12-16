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

from app.core.errors import ConflictError, InvalidCredentialsError, UnauthorizedError
from app.core.security import issue_token
from app.models.plan import AppUser
from app.repositories.account_repository import SqlAlchemyAccountRepository
from app.services.account_service import AccountService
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


def test_settings_change_name_and_password():
    async def test(session):
        repo = SqlAlchemyAccountRepository(session)
        accounts, auth = AccountService(repo), AuthService(repo, SECRET)
        coach = await repo.get_active_coach(2)
        renamed = await accounts.change_display_name(coach, " Laura ")
        assert renamed.display_name == "Laura"
        changed = await accounts.change_password(renamed, PASSWORD, "a new long password")
        assert changed.password_changed_at > coach.password_changed_at
        with pytest.raises(InvalidCredentialsError):
            await auth.login("laura@kinetune.test", PASSWORD)
        assert (await auth.login("laura@kinetune.test", "a new long password"))[0].id == 2

    rolled_back(test)


def test_account_script_operations():
    async def test(session):
        accounts = AccountService(SqlAlchemyAccountRepository(session))
        listed = await accounts.list_accounts()
        assert [(a.email, a.roles, a.is_active) for a in listed[:3]] == [
            ("admin@kinetune.test", ("admin",), True),
            ("laura@kinetune.test", ("coach",), True),
            ("former.coach@kinetune.test", ("coach",), False),
        ]
        created = await accounts.create_coach("Anna@Example.com", "Anna", "a new long password")
        assert (created.email, created.roles, created.is_active) == ("anna@example.com", ("coach",), True)
        # the new hash passes the database check ck_app_user_password_argon2id
        auth = AuthService(SqlAlchemyAccountRepository(session), SECRET)
        assert (await auth.login("anna@example.com", "a new long password"))[0].id == created.id
        with pytest.raises(ConflictError):
            await accounts.create_coach("anna@example.com", "Anna", "a new long password")
        assert not (await accounts.set_active("anna@example.com", False)).is_active
        with pytest.raises(InvalidCredentialsError):
            await auth.login("anna@example.com", "a new long password")
        await accounts.set_active("former.coach@kinetune.test", True)
        await accounts.reset_password("former.coach@kinetune.test", "another long password")
        assert (await auth.login("former.coach@kinetune.test", "another long password"))[0].id == 3

    rolled_back(test)
