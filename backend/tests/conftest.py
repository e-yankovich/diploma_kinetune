"""Shared fixtures: the app wired to the fake repository (no database needed)."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.api.auth import SESSION_COOKIE
from app.api.deps import (
    LlmClientDep,
    get_account_repository,
    get_agent_launcher,
    get_agent_service,
    get_checkin_service,
    get_exercise_service,
    get_group_service,
    get_llm_client,
    get_plan_service,
    get_recommendation_service,
    get_session_service,
)
from app.core.config import Settings, get_settings
from app.core.security import issue_token
from app.db.session import get_session
from app.main import create_app
from app.services.agent_service import AgentService
from app.services.checkin_service import CheckinService
from app.services.exercise_service import ExerciseService
from app.services.group_service import GroupService
from app.services.plan_service import PlanService
from tests.contract import ContractClient
from tests.fakes import (
    COACH,
    NOW,
    FakeAccountRepository,
    FakeAgentRepository,
    FakeCheckinRepository,
    FakeExerciseRepository,
    FakeGroupRepository,
    FakePlanRepository,
    FakeRecommendationRepository,
    FakeSessionRepository,
    ankle_library,
    demo_groups,
    demo_plans,
    demo_sessions,
    recommendation_service,
    session_service,
)

TEST_JWT_SECRET = "test-only-signing-key-of-forty-chars-...."


def make_settings(**values) -> Settings:
    """Settings without the environment's database variables, with a fixed token key."""
    connection = {"db_host": "db", "db_name": "kinetune", "db_user": "kinetune_api", "db_password": "x"}
    return Settings(**{**connection, "jwt_secret": TEST_JWT_SECRET, **values})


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
def groups() -> FakeGroupRepository:
    return demo_groups()


@pytest.fixture
def recommendations() -> FakeRecommendationRepository:
    return FakeRecommendationRepository()


@pytest.fixture
def checkins() -> FakeCheckinRepository:
    return FakeCheckinRepository()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def app(repository, plans, sessions, groups, recommendations, checkins, settings):
    application = create_app()
    application.dependency_overrides[get_exercise_service] = lambda: ExerciseService(repository)
    application.dependency_overrides[get_plan_service] = lambda: PlanService(plans)
    application.dependency_overrides[get_session_service] = lambda: session_service(sessions, recommendations)
    application.dependency_overrides[get_recommendation_service] = lambda: recommendation_service(
        sessions, recommendations
    )
    agent_runs = FakeAgentRepository(sessions)

    def agent_service(client: LlmClientDep) -> AgentService:
        return AgentService(agent_runs, recommendations, sessions, client, clock=lambda: NOW)

    application.dependency_overrides[get_agent_service] = agent_service
    application.dependency_overrides[get_group_service] = lambda: GroupService(
        groups, session_service(sessions, recommendations)
    )
    application.dependency_overrides[get_checkin_service] = lambda: CheckinService(checkins)
    application.dependency_overrides[get_account_repository] = lambda: FakeAccountRepository()
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_session] = lambda: FakeSession()
    return application


@pytest.fixture
def with_agent(app) -> list[int]:
    """A configured language model; the list has the runs that were started (none really works)."""
    launched: list[int] = []
    app.dependency_overrides[get_llm_client] = lambda: SimpleNamespace(model="fake")
    app.dependency_overrides[get_agent_launcher] = lambda: launched.append
    return launched


@pytest.fixture
def client(app) -> ContractClient:
    """Every answer is checked against the OpenAPI document (tests/contract.py).
    Logged in as the demo coach (id 2): a valid session cookie, as after POST /auth/login.
    Tests of a request without a session call client.cookies.clear()."""
    # raise_server_exceptions=False: unhandled errors are returned as 500 like in production
    test_client = ContractClient(app, raise_server_exceptions=False)
    test_client.cookies.set(SESSION_COOKIE, issue_token(COACH.id, TEST_JWT_SECRET, datetime.now(UTC)))
    return test_client
