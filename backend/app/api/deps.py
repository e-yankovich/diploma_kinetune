"""Dependency wiring: router -> service -> repository -> session."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.repositories.account_repository import AccountRepository, SqlAlchemyAccountRepository
from app.repositories.checkin_repository import SqlAlchemyCheckinRepository
from app.repositories.exercise_repository import SqlAlchemyExerciseRepository
from app.repositories.group_repository import SqlAlchemyGroupRepository
from app.repositories.plan_repository import SqlAlchemyPlanRepository
from app.repositories.recommendation_repository import SqlAlchemyRecommendationRepository
from app.repositories.session_repository import SqlAlchemySessionRepository
from app.services.account_service import AccountService
from app.services.checkin_service import CheckinService
from app.services.exercise_service import ExerciseService
from app.services.group_service import GroupService
from app.services.plan_service import PlanService
from app.services.recommendation_service import RecommendationService
from app.services.session_service import SessionService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_exercise_service(session: SessionDep) -> ExerciseService:
    return ExerciseService(SqlAlchemyExerciseRepository(session))


ExerciseServiceDep = Annotated[ExerciseService, Depends(get_exercise_service)]


def get_plan_service(session: SessionDep) -> PlanService:
    return PlanService(SqlAlchemyPlanRepository(session))


PlanServiceDep = Annotated[PlanService, Depends(get_plan_service)]


def get_recommendation_service(session: SessionDep) -> RecommendationService:
    return RecommendationService(
        SqlAlchemyRecommendationRepository(session), SqlAlchemySessionRepository(session)
    )


RecommendationServiceDep = Annotated[RecommendationService, Depends(get_recommendation_service)]


def get_session_service(session: SessionDep) -> SessionService:
    # one database session: the recommendations are saved in the transaction of the session change
    sessions = SqlAlchemySessionRepository(session)
    recommendations = RecommendationService(SqlAlchemyRecommendationRepository(session), sessions)
    return SessionService(sessions, recommendations)


SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]


def get_group_service(session: SessionDep, sessions: SessionServiceDep) -> GroupService:
    return GroupService(SqlAlchemyGroupRepository(session), sessions)


GroupServiceDep = Annotated[GroupService, Depends(get_group_service)]


def get_checkin_service(session: SessionDep) -> CheckinService:
    return CheckinService(SqlAlchemyCheckinRepository(session))


CheckinServiceDep = Annotated[CheckinService, Depends(get_checkin_service)]


def get_account_repository(session: SessionDep) -> AccountRepository:
    return SqlAlchemyAccountRepository(session)


AccountRepositoryDep = Annotated[AccountRepository, Depends(get_account_repository)]


def get_account_service(accounts: AccountRepositoryDep) -> AccountService:
    return AccountService(accounts)


AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]
