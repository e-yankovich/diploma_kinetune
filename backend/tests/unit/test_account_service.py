"""Settings (name, password) and the account script operations (no database)."""

import asyncio
import io
from datetime import UTC, datetime

import pytest

from app.cli.accounts import build_parser, describe, read_password, run
from app.core.errors import ConflictError, InvalidValueError, NotFoundError
from app.core.security import hash_password, password_problem, verify_password
from app.repositories.account_repository import AccountRow
from app.services.account_service import AccountService
from tests.fakes import COACH, FakeAccountRepository

PASSWORD = "Test-Only-2026!"
NEW = "a new long password"


def run_(coro):
    return asyncio.run(coro)


@pytest.fixture
def accounts() -> FakeAccountRepository:
    return FakeAccountRepository(password_hashes={COACH.id: hash_password(PASSWORD)})


def location(error: InvalidValueError) -> str:
    return error.details[0]["location"]


@pytest.mark.parametrize(
    "password, problem",
    [("short", "at least 10"), (" " * 12, "only spaces"), ("x" * 257, "at most 256"), ("x" * 10, None)],
)
def test_password_rules(password, problem):
    result = password_problem(password)
    assert (result is None) if problem is None else (problem in result)


class TestDisplayName:
    def test_trimmed_and_saved(self, accounts):
        coach = run_(AccountService(accounts).change_display_name(COACH, "  Laura   K.  "))
        assert coach.display_name == "Laura K." and accounts.commits == 1

    def test_unchanged_writes_nothing(self, accounts):
        run_(AccountService(accounts).change_display_name(COACH, COACH.display_name))
        assert accounts.commits == 0

    @pytest.mark.parametrize("name", ["   ", "x" * 81])
    def test_empty_or_long_refused(self, accounts, name):
        with pytest.raises(InvalidValueError) as error:
            run_(AccountService(accounts).change_display_name(COACH, name))
        assert location(error.value) == "body.display_name"


class TestChangePassword:
    def test_stores_a_new_hash_and_moves_the_change_time(self, accounts):
        before = datetime.now(UTC)
        coach = run_(AccountService(accounts).change_password(COACH, PASSWORD, NEW))
        assert verify_password(accounts.password_hashes[COACH.id], NEW)
        assert coach.password_changed_at >= before and accounts.commits == 1

    @pytest.mark.parametrize(
        "current, new, field",
        [
            ("wrong password", NEW, "body.current_password"),
            (PASSWORD, "short", "body.new_password"),
            (PASSWORD, PASSWORD, "body.new_password"),
        ],
    )
    def test_refused_without_a_change(self, accounts, current, new, field):
        with pytest.raises(InvalidValueError) as error:
            run_(AccountService(accounts).change_password(COACH, current, new))
        assert location(error.value) == field
        assert accounts.commits == 0 and verify_password(accounts.password_hashes[COACH.id], PASSWORD)


class TestAccountScript:
    def test_create_a_coach(self, accounts):
        row = run_(AccountService(accounts).create_coach(" Anna@Example.COM ", " Anna ", NEW))
        assert (row.email, row.display_name, row.is_active, row.roles) == (
            "anna@example.com",
            "Anna",
            True,
            ("coach",),
        )
        assert verify_password(accounts.password_hashes[row.id], NEW)

    @pytest.mark.parametrize(
        "email, name, password, field",
        [
            ("not-an-email", "Anna", NEW, "email"),
            ("a@b.lt", " ", NEW, "name"),
            ("a@b.lt", "Anna", "short", "password"),
        ],
    )
    def test_create_refuses_invalid_values(self, accounts, email, name, password, field):
        with pytest.raises(InvalidValueError) as error:
            run_(AccountService(accounts).create_coach(email, name, password))
        assert location(error.value) == field and accounts.commits == 0

    def test_create_refuses_a_used_email(self, accounts):
        with pytest.raises(ConflictError, match="already exists"):
            run_(AccountService(accounts).create_coach("LAURA@kinetune.test", "Laura", NEW))

    def test_reset_password_and_deactivate(self, accounts):
        service = AccountService(accounts)
        run_(service.reset_password("laura@kinetune.test", NEW))
        assert verify_password(accounts.password_hashes[COACH.id], NEW)
        row = run_(service.set_active("laura@kinetune.test", False))
        assert not row.is_active and COACH.id not in accounts.coaches
        assert run_(service.set_active("laura@kinetune.test", True)).is_active

    def test_unknown_email(self, accounts):
        with pytest.raises(NotFoundError):
            run_(AccountService(accounts).reset_password("nobody@example.com", NEW))


class TestCli:
    def test_password_is_never_an_argument(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["create", "--email", "a@b.lt", "--name", "A", "--password", NEW])

    def test_password_from_stdin_or_asked_twice(self):
        assert read_password(True, io.StringIO(NEW + "\n")) == NEW
        answers = iter([NEW, NEW])
        assert read_password(False, prompt=lambda _: next(answers)) == NEW
        answers = iter([NEW, "other"])
        with pytest.raises(SystemExit, match="do not match"):
            read_password(False, prompt=lambda _: next(answers))

    def test_commands(self, accounts, monkeypatch):
        service, out = AccountService(accounts), io.StringIO()
        monkeypatch.setattr("sys.stdin", io.StringIO(NEW + "\n"))
        args = build_parser().parse_args(
            ["create", "--email", "anna@example.com", "--name", "Anna", "--password-stdin"]
        )
        run_(run(args, service, out))
        run_(run(build_parser().parse_args(["deactivate", "--email", "anna@example.com"]), service, out))
        run_(run(build_parser().parse_args(["list"]), service, out))
        text = out.getvalue()
        assert "created" in text and "deactivated" in text and "anna@example.com" in text
        assert NEW not in text

    def test_describe(self):
        row = AccountRow(
            2, "laura@kinetune.test", "Laura", False, ("coach",), datetime(2026, 12, 16, 9, 5, tzinfo=UTC)
        )
        assert describe(row).split() == [
            "2",
            "laura@kinetune.test",
            "Laura",
            "coach",
            "inactive",
            "2026-12-16",
            "09:05",
            "UTC",
        ]
