"""Shared fixtures: the app wired to the fake repository (no database needed)."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import (
    get_account_repository,
    get_checkin_service,
    get_exercise_service,
    get_plan_service,
    get_session_service,
)
from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.main import create_app
from app.services.checkin_service import CheckinService
from app.services.exercise_service import ExerciseService
from app.services.plan_service import PlanService
from app.services.session_service import SessionService
from tests.fakes import (
    COACH,
    NOW,
    FakeAccountRepository,
    FakeCheckinRepository,
    FakeExerciseRepository,
    FakePlanRepository,
    FakeSessionRepository,
    ankle_library,
    demo_plans,
    demo_sessions,
)


def make_settings(**values) -> Settings:
    """Settings without the environment's database variables."""
    connection = {"db_host": "db", "db_name": "kinetune", "db_user": "kinetune_api", "db_password": "x"}
    return Settings(**{**connection, **values})


class FakeSession:
    """Stands in for AsyncSession in the health check."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def execute(self, _statement):
        if self.error:
            raise self.error
        return None


@pytest.fixture
def repository() -> FakeExerciseRepository:
    return ankle_library()


@pytest.fixture
def plans() -> FakePlanRepository:
    return demo_plans()


@pytest.fixture
def sessions() -> FakeSessionRepository:
    return demo_sessions()


@pytest.fixture
def checkins() -> FakeCheckinRepository:
    return FakeCheckinRepository()


@pytest.fixture
def settings() -> Settings:
    """The development coach stub acts as the demo coach (id 2)."""
    return make_settings(dev_coach_id=COACH.id)


@pytest.fixture
def app(repository, plans, sessions, checkins, settings):
    application = create_app()
    application.dependency_overrides[get_exercise_service] = lambda: ExerciseService(repository)
    application.dependency_overrides[get_plan_service] = lambda: PlanService(plans)
    application.dependency_overrides[get_session_service] = lambda: SessionService(
        sessions, clock=lambda: NOW
    )
    application.dependency_overrides[get_checkin_service] = lambda: CheckinService(checkins)
    application.dependency_overrides[get_account_repository] = lambda: FakeAccountRepository()
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_session] = lambda: FakeSession()
    return application


@pytest.fixture
def client(app) -> TestClient:
    # raise_server_exceptions=False: unhandled errors are returned as 500 like in production
    return TestClient(app, raise_server_exceptions=False)
