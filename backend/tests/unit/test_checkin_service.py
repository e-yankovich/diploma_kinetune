"""The public check-in form with the fake repository (no database)."""

import asyncio

import pytest

from app.core.errors import CheckinClosedError, CheckinFullError, InvalidValueError, NotFoundError
from app.schemas.checkin import CheckinCreate
from app.services.checkin_service import CheckinService
from tests.fakes import CLOSED_TOKEN, FULL_TOKEN, OPEN_TOKEN, FakeCheckinRepository


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def repo():
    return FakeCheckinRepository()


@pytest.fixture
def service(repo):
    return CheckinService(repo)


def answer(**fields) -> CheckinCreate:
    return CheckinCreate(**{"energy": "low", "poor_sleep": True, "language": "ru", **fields})


class TestForm:
    def test_open_form_has_group_start_and_body_parts_in_both_languages(self, service):
        form = run(service.get_form(OPEN_TOKEN))
        assert (form.status, form.coach_name) == ("open", "Laura (demo coach)")
        assert not hasattr(form, "group_name")  # participants do not see the group
        assert [(a.code, a.name_ru) for a in form.body_areas] == [
            ("lower_back", "Поясница"),
            ("knee", "Колено"),
        ]
        assert not hasattr(form, "id")  # no session id in the public form

    @pytest.mark.parametrize("token", [CLOSED_TOKEN, FULL_TOKEN])
    def test_closed_or_full_is_shown_as_closed(self, service, token):
        assert run(service.get_form(token)).status == "closed"

    def test_unknown_token(self, service):
        with pytest.raises(NotFoundError):
            run(service.get_form("x" * 43))


class TestSubmit:
    def test_stores_only_the_answers_without_duplicates(self, service, repo):
        run(service.submit(OPEN_TOKEN, answer(discomfort=[9, 6, 9])))
        assert repo.added == [(1, {"energy": "low", "poor_sleep": True, "language": "ru"}, [6, 9])]
        assert repo.locked == [OPEN_TOKEN] and repo.commits == 1

    def test_no_discomfort_is_fine(self, service, repo):
        run(service.submit(OPEN_TOKEN, answer(energy="high", poor_sleep=False, language="en")))
        assert repo.added[0][2] == []

    def test_only_body_parts_of_the_form(self, service, repo):
        with pytest.raises(InvalidValueError) as err:
            run(service.submit(OPEN_TOKEN, answer(discomfort=[7])))  # abdomen: not in the form
        assert err.value.details[0]["location"] == "body.discomfort"
        assert repo.added == []

    def test_closed_session_refused_without_its_id(self, service, repo):
        with pytest.raises(CheckinClosedError) as err:
            run(service.submit(CLOSED_TOKEN, answer()))
        assert "2" not in err.value.message
        assert repo.added == []

    def test_the_31st_answer_is_refused(self, service, repo):
        with pytest.raises(CheckinFullError):
            run(service.submit(FULL_TOKEN, answer()))
        assert repo.added == []

    def test_unknown_token(self, service):
        with pytest.raises(NotFoundError):
            run(service.submit("x" * 43, answer()))
