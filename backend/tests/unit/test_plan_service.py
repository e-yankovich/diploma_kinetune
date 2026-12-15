"""Unit tests of PlanService and the display status (no database)."""

import asyncio

import pytest

from app.core.errors import NotFoundError
from app.repositories.plan_repository import PlanFilter
from app.schemas.pagination import PageParams
from app.schemas.plan import PlanDisplayStatus, display_status
from app.services.plan_service import PlanService
from tests.fakes import COACH, demo_plans


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "status, is_locked, expected",
    [
        ("draft", False, PlanDisplayStatus.DRAFT),
        ("completed", False, PlanDisplayStatus.DRAFT),  # warnings not confirmed yet
        ("reviewed", False, PlanDisplayStatus.READY),
        ("reviewed", True, PlanDisplayStatus.LOCKED),
        ("draft", True, PlanDisplayStatus.LOCKED),  # cannot happen in the database; locked wins
    ],
)
def test_display_status(status, is_locked, expected):
    assert display_status(status, is_locked) == expected


class TestPlanService:
    def test_list_returns_only_the_coach_plans_as_a_page(self):
        service = PlanService(demo_plans())
        page = run(service.list_plans(COACH.id, PlanFilter(), PageParams(limit=1)))
        assert (page.total, page.limit, page.offset) == (2, 1, 0)
        [plan] = page.items
        assert (plan.id, plan.display_status, plan.is_locked, plan.used_count) == (
            1,
            PlanDisplayStatus.LOCKED,
            True,
            2,
        )

    def test_get_plan_returns_the_items_in_class_order(self):
        plan = run(PlanService(demo_plans()).get_plan(COACH.id, 1))
        assert [i.id for i in plan.items] == [101, 107, 108]
        pair = plan.items[1:]
        assert [i.side for i in pair] == ["left", "right"]
        assert pair[0].exercise.is_symmetric is False and pair[0].exercise.mode == "static"
        assert plan.duration_sec == sum(i.duration_sec for i in plan.items)

    def test_plan_without_items(self):
        plan = run(PlanService(demo_plans()).get_plan(COACH.id, 4))
        assert plan.items == [] and plan.display_status == PlanDisplayStatus.DRAFT

    @pytest.mark.parametrize("plan_id", [8, 999])  # another coach's plan, a missing plan
    def test_plan_of_another_coach_is_not_found(self, plan_id):
        with pytest.raises(NotFoundError, match=f"Plan {plan_id} does not exist"):
            run(PlanService(demo_plans()).get_plan(COACH.id, plan_id))
