"""Unit tests of the group history (US6.2): order of the factors, shares, kinds of changes."""

import asyncio

from app.repositories.group_repository import AcceptedRow, GroupAreaRow, GroupTotalsRow, RecentFactorsRow
from app.schemas.pagination import PageParams
from app.services.group_service import RECENT_CLASSES, GroupService
from tests.fakes import COACH, FakeGroupRepository, demo_groups, demo_sessions, session_service


def service_for(repo: FakeGroupRepository) -> GroupService:
    return GroupService(repo, session_service(demo_sessions()))


def test_factors_most_frequent_first_and_only_reported_ones():
    repo = demo_groups()
    repo.recent = RecentFactorsRow(
        5, low_energy=4, poor_sleep=0, areas=[GroupAreaRow(6, "lower_back", "Lower back", 1), KNEE]
    )
    summary = asyncio.run(service_for(repo).summary(COACH.id, "Tuesday evening"))
    assert [(f.factor, f.name, f.class_count) for f in summary.factors] == [
        ("discomfort", "Knee", 4),  # a tie: body parts before energy and sleep
        ("low_energy", None, 4),
        ("discomfort", "Lower back", 1),
    ]
    assert summary.recent_class_count == 5
    assert repo.asked_classes == RECENT_CLASSES == 10


KNEE = GroupAreaRow(9, "knee", "Knee", 4)


def test_average_and_share_are_calculated_from_the_sums():
    repo = demo_groups()
    repo.group_totals = GroupTotalsRow("Tuesday evening", 3, 20 / 3, checkin_total=13, base_total=20)
    summary = asyncio.run(service_for(repo).summary(COACH.id, "tuesday  EVENING"))
    assert summary.group_name == "Tuesday evening"  # as in the latest class
    assert (summary.average_present, summary.checkin_share) == (6.7, 0.65)


def test_unknown_group_has_no_classes_and_no_shares():
    repo = FakeGroupRepository()
    summary = asyncio.run(service_for(repo).summary(COACH.id, "Nobody"))
    assert summary.model_dump() == {
        "group_name": "Nobody",
        "class_count": 0,
        "average_present": None,
        "checkin_share": None,
        "recent_class_count": 0,
        "factors": [],
    }


def test_an_accepted_warning_is_an_advice_without_a_new_exercise():
    repo = demo_groups()
    repo.rows[0].accepted[:] = [
        AcceptedRow("replacement", False, "A", "B"),
        AcceptedRow("alternative", False, "C", "D"),
        AcceptedRow("alternative", True, "E", None),
    ]
    page = asyncio.run(service_for(repo).list_sessions(COACH.id, "Tuesday evening", PageParams()))
    assert [(c.kind, c.exercise_name, c.new_exercise_name) for c in page.items[0].accepted_changes] == [
        ("replacement", "A", "B"),
        ("alternative", "C", "D"),
        ("advice", "E", None),
    ]
