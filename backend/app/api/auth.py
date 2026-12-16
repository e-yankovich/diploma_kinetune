"""The current coach of a request: one dependency for every coach endpoint (NFR5).

The coach logs in with e-mail and password (POST /api/v1/auth/login) and gets
an access token in an HttpOnly cookie, so page scripts can never read it.
Every coach endpoint depends on CurrentCoach, which checks that cookie.

CSRF: the cookie is SameSite=Strict, so browsers never send it with a request
started by another site. As a second layer, a state-changing request that
carries an Origin header must come from the same host (check_same_origin).

Rate limit: every authenticated coach request counts for its account
(app.core.rate_limit); over the limit -> 429 with Retry-After.

Development only, until the login page is built (plan step 6.3): a request
WITHOUT the cookie acts as the coach named by DEV_COACH_ID. Production refuses
that setting (app.core.config). A request WITH a cookie is always checked;
an invalid cookie is never replaced by the development coach.
"""

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyCookie

from app.api.deps import AccountRepositoryDep
from app.core.config import Settings, get_settings
from app.core.errors import OriginNotAllowedError, TooManyRequestsError, UnauthorizedError
from app.core.rate_limit import RateLimits
from app.repositories.account_repository import AccountRepository, Coach
from app.services.auth_service import AuthService

SESSION_COOKIE = "kinetune_session"
# the cookie is sent only to the API, not with the pages and assets
SESSION_COOKIE_PATH = "/api"

# Declares the cookie scheme in the OpenAPI document, so every coach
# operation is marked as protected.
session_cookie = APIKeyCookie(
    name=SESSION_COOKIE,
    scheme_name="cookieAuth",
    description="Coach access token, set by POST /api/v1/auth/login (HttpOnly cookie, 7 days)",
    auto_error=False,
)

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def check_same_origin(request: Request) -> None:
    """Refuses a state-changing request whose Origin is another host (403).

    Browsers send Origin with every POST, PATCH and DELETE; tools such as curl
    send none, and they carry no browser cookie to abuse, so a missing Origin
    is allowed. "null" (sandboxed pages, some redirects) is refused.
    """
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None:
        return
    if origin == "null" or urlsplit(origin).netloc != request.headers.get("host"):
        raise OriginNotAllowedError()


SameOrigin = Depends(check_same_origin)


def get_rate_limits(request: Request) -> RateLimits:
    return request.app.state.rate_limits


RateLimitsDep = Annotated[RateLimits, Depends(get_rate_limits)]


def get_auth_service(
    accounts: AccountRepositoryDep, settings: Annotated[Settings, Depends(get_settings)]
) -> AuthService:
    return AuthService(accounts, settings.jwt_secret)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_coach(
    request: Request,
    auth: AuthServiceDep,
    accounts: AccountRepositoryDep,
    settings: Annotated[Settings, Depends(get_settings)],
    limits: RateLimitsDep,
    token: Annotated[str | None, Security(session_cookie)],
) -> Coach:
    check_same_origin(request)
    coach = await _coach_of(token, auth, accounts, settings)
    wait = limits.coach.hit(f"coach:{coach.id}")
    if wait is not None:
        raise TooManyRequestsError("Too many requests; try again in a moment", wait)
    return coach


async def _coach_of(
    token: str | None, auth: AuthService, accounts: AccountRepository, settings: Settings
) -> Coach:
    if token:
        return await auth.authenticate(token)
    if settings.dev_coach_id is not None:
        coach = await accounts.get_active_coach(settings.dev_coach_id)
        if coach is not None:
            return coach
    raise UnauthorizedError("Authentication required")


CurrentCoach = Annotated[Coach, Depends(get_current_coach)]
