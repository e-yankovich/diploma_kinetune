"""Coach login and logout (NFR5). There is no sign-up and no "forgot password":
coach accounts are created and reset by a maintenance script.

The access token is set as an HttpOnly, SameSite=Strict cookie on /api for
TOKEN_LIFETIME (7 days); it is never in a response body, so page scripts
cannot read it. Login and logout check the Origin header like every
state-changing coach request (app.api.auth.check_same_origin).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.auth import SESSION_COOKIE, SESSION_COOKIE_PATH, AuthServiceDep, CurrentCoach, SameOrigin
from app.core.config import Settings, get_settings
from app.core.security import TOKEN_LIFETIME
from app.repositories.account_repository import Coach
from app.schemas.auth import CoachAccount, LoginRequest
from app.schemas.errors import FORBIDDEN, PUBLIC, UNAUTHORIZED, UNAVAILABLE, VALIDATION

router = APIRouter(prefix="/auth", tags=["Authentication"], responses=UNAVAILABLE)

SettingsDep = Annotated[Settings, Depends(get_settings)]
# login data and the current account are never stored by a browser or a proxy cache
NO_STORE = {"Cache-Control": "no-store"}


def _account(coach: Coach) -> CoachAccount:
    return CoachAccount(id=coach.id, email=coach.email, display_name=coach.display_name)


@router.post(
    "/login",
    response_model=CoachAccount,
    summary="Log in as a coach",
    description="Checks the e-mail (case is ignored) and the password. On success the access token "
    "is set as the HttpOnly cookie `kinetune_session` (path `/api`, SameSite=Strict, 7 days) and "
    "the body is the coach account. A wrong e-mail, a wrong password and an inactive account all "
    'answer the same 401 `invalid_credentials` ("Wrong email or password").',
    responses={**UNAUTHORIZED, **FORBIDDEN, **VALIDATION},
    dependencies=[SameOrigin],
    openapi_extra=PUBLIC,
)
async def login(
    body: LoginRequest, auth: AuthServiceDep, settings: SettingsDep, response: Response
) -> CoachAccount:
    coach, token = await auth.login(body.email, body.password)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(TOKEN_LIFETIME.total_seconds()),
        path=SESSION_COOKIE_PATH,
        secure=bool(settings.cookie_secure),
        httponly=True,
        samesite="strict",
    )
    response.headers.update(NO_STORE)
    return _account(coach)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out",
    description="Removes the session cookie of this browser. Works also without a valid session "
    "(always 204). Other devices stay logged in until their token expires or the password is changed.",
    responses=FORBIDDEN,
    dependencies=[SameOrigin],
    openapi_extra=PUBLIC,
)
async def logout(settings: SettingsDep) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT, headers=NO_STORE)
    response.delete_cookie(
        SESSION_COOKIE,
        path=SESSION_COOKIE_PATH,
        secure=bool(settings.cookie_secure),
        httponly=True,
        samesite="strict",
    )
    return response


@router.get(
    "/me",
    response_model=CoachAccount,
    summary="The logged-in coach",
    description="The frontend asks this on start to learn whether the coach is logged in "
    "(the cookie itself is not readable by scripts).",
    responses=UNAUTHORIZED,
)
async def me(coach: CurrentCoach, response: Response) -> CoachAccount:
    response.headers.update(NO_STORE)
    return _account(coach)
