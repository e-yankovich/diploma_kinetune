"""Session service rules with the fake repository and a fixed clock (no database)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import (
    CheckinClosedError,
    InvalidValueError,
    NotFoundError,
    PlanNotReadyError,
    SessionDateFixedError,
    SessionHasCheckinsError,
    SessionNotEditableError,
)
from app.core.studio import STUDIO_TIME_ZONE
from app.repositories.session_repository import ClassExerciseRow, ClassItemRow, ClassVersionRow
from app.schemas.pagination import PageParams
from app.schemas.session import (
    SessionCreate,
    SessionDisplayStatus,
    SessionScope,
    SessionUpdate,
)
from app.services.session_service import new_checkin_token, session_display_status
from tests.fakes import COACH, NOW, demo_sessions, make_session_row, session_service

OTHER_COACH = 99


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def repo():
    return demo_sessions()


@pytest.fixture
def service(repo):
    return session_service(repo)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment in December 2026, studio time (Vilnius)."""
    return datetime(2026, 12, day, hour, minute, tzinfo=STUDIO_TIME_ZONE)


class TestDisplayStatus:
    @pytest.mark.parametrize(
        ("status", "starts", "expected"),
        [
            ("open", at(15, 19), SessionDisplayStatus.CHECKIN_OPEN),  # today
            ("open", at(16, 19), SessionDisplayStatus.SCHEDULED),  # a later day
            ("open", at(15, 1), SessionDisplayStatus.NOT_COMPLETED),  # ended this morning
            ("closed", at(15, 19), SessionDisplayStatus.CHECKIN_CLOSED),
            ("closed", at(14, 19), SessionDisplayStatus.NOT_COMPLETED),
            ("reviewed", at(15, 19), SessionDisplayStatus.READY),
            ("done", at(14, 19), SessionDisplayStatus.COMPLETED),
        ],
    )
    def test_follows_status_day_and_planned_end(self, status, starts, expected):
        row = make_session_row(1, starts, status=status)
        assert session_display_status(row, NOW) == expected

    def test_today_is_the_studio_day_not_the_utc_day(self):
        # 00:30 in Vilnius on the 16th is still the 15th in UTC
        late = datetime(2026, 12, 15, 22, 30, tzinfo=UTC)
        row = make_session_row(1, at(16, 19))
        assert session_display_status(row, late) == SessionDisplayStatus.CHECKIN_OPEN


class TestReading:
    def test_list_maps_rows_and_passes_the_scope(self, service, repo):
        page = run(service.list_sessions(COACH.id, SessionScope.PAST, PageParams(limit=1)))
        assert repo.last_scope == SessionScope.PAST
        assert page.total == 2 and len(page.items) == 1
        first = page.items[0]
        assert first.ends_at - first.starts_at == timedelta(minutes=45)
        assert first.plan.display_status == "ready"
        assert first.checkin_count == 4

    def test_detail_has_the_token_and_hides_other_coaches(self, service):
        assert run(service.get_session(COACH.id, 1)).checkin_token == "t" * 43
        with pytest.raises(NotFoundError):
            run(service.get_session(OTHER_COACH, 1))

    def test_count_and_summary(self, service):
        count = run(service.checkin_count(COACH.id, 1))
        assert (count.count, count.status) == (4, "open")
        summary = run(service.checkin_summary(COACH.id, 1))
        assert summary.base_count == 4 and summary.checkins_exceed_present
        assert [(d.code, d.count) for d in summary.discomfort] == [("lower_back", 2), ("knee", 0)]
        with pytest.raises(NotFoundError):
            run(service.checkin_summary(OTHER_COACH, 1))
        with pytest.raises(NotFoundError):
            run(service.checkin_count(COACH.id, 77))

    def test_group_suggestions(self, service):
        assert run(service.group_names(COACH.id, "morn")) == ["Morning group"]


class TestCreate:
    def test_creates_with_a_new_random_token(self, service, repo):
        data = SessionCreate(plan_id=3, group_name="  Evening flow ", starts_at=at(22, 19))
        created = run(service.create_session(COACH.id, data))
        values = repo.created[0]
        assert values["group_name"] == "Evening flow"
        assert len(values["checkin_token"]) == 43
        assert values["checkin_token"] != new_checkin_token()
        assert created.plan.id == 3 and repo.commits == 1

    @pytest.mark.parametrize("plan_id", [5])  # a draft
    def test_needs_a_ready_plan(self, service, plan_id):
        with pytest.raises(PlanNotReadyError):
            run(
                service.create_session(
                    COACH.id, SessionCreate(plan_id=plan_id, group_name="G", starts_at=at(22, 19))
                )
            )

    def test_unknown_plan_is_a_validation_error(self, service):
        with pytest.raises(InvalidValueError) as err:
            run(
                service.create_session(
                    COACH.id, SessionCreate(plan_id=404, group_name="G", starts_at=at(22, 19))
                )
            )
        assert err.value.details[0]["location"] == "body.plan_id"

    def test_earlier_today_is_allowed_a_past_day_is_not(self, service):
        run(service.create_session(COACH.id, SessionCreate(plan_id=1, group_name="G", starts_at=at(15, 8))))
        with pytest.raises(InvalidValueError, match="Invalid request"):
            run(
                service.create_session(
                    COACH.id, SessionCreate(plan_id=1, group_name="G", starts_at=at(14, 23))
                )
            )
        with pytest.raises(InvalidValueError):
            far = NOW + timedelta(days=400)
            run(service.create_session(COACH.id, SessionCreate(plan_id=1, group_name="G", starts_at=far)))


class TestUpdate:
    def test_changes_only_the_fields_sent(self, service, repo):
        run(service.update_session(COACH.id, 2, SessionUpdate(group_name="Weekend flow")))
        assert repo.updates == [(2, {"group_name": "Weekend flow"})]

    def test_nothing_sent_writes_nothing(self, service, repo):
        run(service.update_session(COACH.id, 2, SessionUpdate()))
        assert repo.updates == [] and repo.commits == 0

    def test_null_is_refused(self, service):
        with pytest.raises(InvalidValueError):
            run(service.update_session(COACH.id, 2, SessionUpdate(group_name=None)))

    def test_after_the_first_checkin_the_date_is_fixed(self, service, repo):
        run(service.update_session(COACH.id, 1, SessionUpdate(starts_at=at(15, 20))))  # same day
        assert repo.updates[-1][1]["starts_at"] == at(15, 20)
        with pytest.raises(SessionDateFixedError):
            run(service.update_session(COACH.id, 1, SessionUpdate(starts_at=at(16, 19))))
        # without check-ins the date can move
        run(service.update_session(COACH.id, 2, SessionUpdate(starts_at=at(23, 10))))

    def test_new_plan_must_be_ready(self, service):
        with pytest.raises(PlanNotReadyError):
            run(service.update_session(COACH.id, 2, SessionUpdate(plan_id=5)))
        run(service.update_session(COACH.id, 2, SessionUpdate(plan_id=3)))

    def test_details_only_while_open_participants_only_while_closed(self, service, repo):
        with pytest.raises(SessionNotEditableError):
            run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=8)))
        run(service.close_checkin(COACH.id, 1, 6))
        with pytest.raises(SessionNotEditableError):
            run(service.update_session(COACH.id, 1, SessionUpdate(group_name="Other")))
        run(service.update_session(COACH.id, 1, SessionUpdate(participants_present=8)))
        assert repo.sessions[1].participants_present == 8

    def test_unknown_session(self, service):
        with pytest.raises(NotFoundError):
            run(service.update_session(OTHER_COACH, 2, SessionUpdate(group_name="X")))


class TestDelete:
    def test_only_open_and_without_checkins(self, service, repo):
        with pytest.raises(SessionHasCheckinsError):
            run(service.delete_session(COACH.id, 1))
        run(service.delete_session(COACH.id, 2))
        assert repo.deleted == [2]

    def test_closed_session_is_history(self, service, repo):
        repo.sessions[2] = make_session_row(2, at(22, 19), status="closed", participants_present=5)
        with pytest.raises(SessionNotEditableError):
            run(service.delete_session(COACH.id, 2))


class TestClose:
    def test_closes_with_participants_present(self, service, repo):
        detail = run(service.close_checkin(COACH.id, 1, 3))  # fewer than the 4 check-ins: allowed
        assert repo.updates == [(1, {"status": "closed", "participants_present": 3})]
        assert detail.participants_present == 3

    def test_twice_is_refused(self, service):
        run(service.close_checkin(COACH.id, 1, 8))
        with pytest.raises(CheckinClosedError):
            run(service.close_checkin(COACH.id, 1, 8))

    def test_needs_a_ready_plan(self, service, repo):
        repo.plan_status[1] = "completed"
        with pytest.raises(PlanNotReadyError):
            run(service.close_checkin(COACH.id, 1, 8))


class TestFinishClass:
    def test_ready_class_becomes_done(self, service, repo):
        repo.sessions[1] = make_session_row(
            1, datetime(2026, 12, 15, 17, 0, tzinfo=UTC), status="reviewed", participants_present=8
        )
        detail = run(service.finish_class(COACH.id, 1, None))
        assert repo.updates == [(1, {"status": "done"})]
        assert detail.status == "done"
        assert detail.display_status == SessionDisplayStatus.COMPLETED

    def test_open_class_without_checkins_goes_to_done_in_one_step(self, service, repo):
        commits = repo.commits
        detail = run(service.finish_class(COACH.id, 2, 6))
        assert repo.updates == [
            (2, {"status": "closed", "participants_present": 6}),
            (2, {"status": "reviewed"}),
            (2, {"status": "done"}),
        ]
        assert repo.commits == commits + 1
        assert detail.participants_present == 6

    def test_open_class_without_checkins_needs_the_number(self, service, repo):
        with pytest.raises(InvalidValueError) as error:
            run(service.finish_class(COACH.id, 2, None))
        assert error.value.details[0]["location"] == "body.participants_present"
        assert repo.updates == []

    def test_number_only_for_an_open_class(self, service, repo):
        repo.sessions[1] = make_session_row(
            1, datetime(2026, 12, 15, 17, 0, tzinfo=UTC), status="reviewed", participants_present=8
        )
        with pytest.raises(InvalidValueError):
            run(service.finish_class(COACH.id, 1, 9))
        assert repo.updates == []

    def test_open_class_needs_a_ready_plan(self, service, repo):
        repo.sessions[2] = make_session_row(2, datetime(2026, 12, 22, 17, 0, tzinfo=UTC), plan_id=5)
        with pytest.raises(PlanNotReadyError):
            run(service.finish_class(COACH.id, 2, 6))

    @pytest.mark.parametrize(
        ("session_id", "status", "checkins"),
        [(1, "open", 4), (1, "closed", 4), (1, "done", 4)],
    )
    def test_refused_with_checkins_open_while_preparing_and_when_done(
        self, service, repo, session_id, status, checkins
    ):
        repo.sessions[session_id] = make_session_row(
            session_id,
            datetime(2026, 12, 15, 17, 0, tzinfo=UTC),
            status=status,
            checkin_count=checkins,
            participants_present=None if status == "open" else 8,
        )
        with pytest.raises(SessionNotEditableError):
            run(service.finish_class(COACH.id, session_id, 8 if status == "open" else None))
        assert repo.updates == []

    def test_unknown_session(self, service):
        with pytest.raises(NotFoundError):
            run(service.finish_class(OTHER_COACH, 1, None))


class TestAutoComplete:
    def test_ready_class_is_done_15_minutes_after_its_planned_end(self, repo):
        # planned end 17:45 UTC; done after 18:00, not at 17:59
        repo.sessions[1] = make_session_row(
            1, datetime(2026, 12, 15, 17, 0, tzinfo=UTC), status="reviewed", participants_present=8
        )
        before = session_service(repo, clock=lambda: datetime(2026, 12, 15, 17, 59, tzinfo=UTC))
        assert run(before.get_session(COACH.id, 1)).status == "reviewed"
        after = session_service(repo, clock=lambda: datetime(2026, 12, 15, 18, 1, tzinfo=UTC))
        assert run(after.get_session(COACH.id, 1)).status == "done"
        assert repo.completed == [1]

    def test_open_and_closed_classes_are_never_completed(self, repo):
        repo.sessions[2] = make_session_row(
            2, datetime(2026, 12, 15, 8, 0, tzinfo=UTC), status="closed", participants_present=5
        )
        late = session_service(repo, clock=lambda: datetime(2026, 12, 16, 12, 0, tzinfo=UTC))
        page = run(late.list_sessions(COACH.id, SessionScope.PAST, PageParams()))
        assert {s.status for s in page.items} == {"open", "closed"}
        assert repo.completed == []


class TestClassPlan:
    def test_maps_the_items_with_replacements_alternatives_and_advice(self, service, repo):
        pigeon = ClassExerciseRow(30, "Pigeon Stretch – Dynamic", False)
        figure_four = ClassExerciseRow(31, "Supine Figure-Four Stretch – Dynamic", False)
        neck = ClassExerciseRow(1, "Neck Circles – Dynamic", True)
        legs = ClassExerciseRow(2, "Leg Swings", False)
        repo.class_items[1] = [
            ClassItemRow(
                101, "warm_up", 1, "both", neck, 20, 80, None, [ClassVersionRow(legs, 10, 40)], False
            ),
            ClassItemRow(112, "main", 1, "both", figure_four, 30, 120, pigeon, [], True),
        ]
        plan = run(service.class_plan(COACH.id, 1))
        assert plan.duration_sec == 200
        first, second = plan.items
        assert first.alternatives[0].exercise.name == "Leg Swings"
        assert first.replaced_exercise is None and not first.keep_in_mind
        assert second.exercise.name == "Supine Figure-Four Stretch – Dynamic"
        assert second.replaced_exercise.name == "Pigeon Stretch – Dynamic"
        assert second.keep_in_mind

    def test_unknown_session(self, service):
        with pytest.raises(NotFoundError):
            run(service.class_plan(OTHER_COACH, 1))
