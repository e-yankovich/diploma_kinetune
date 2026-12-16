"""Coach login and logout (NFR5) and the coach's own account (Settings: name,
password). There is no sign-up and no "forgot password": coach accounts are
created and reset by the account script (app.cli.accounts).

The access token is set as an HttpOnly, SameSite=Strict cookie on /api for
TOKEN_LIFETIME (7 days); it is never in a response body, so page scripts
cannot read it. Login and logout check the Origin header like every
state-changing coach request (app.api.auth.check_same_origin).

Failed logins are limited per e-mail (5 in any 15 minutes, then 429); a wrong
current password in Settings counts for the coach's e-mail the same way, so a
stolen session cannot be used to guess the password.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.auth import (
    SESSION_COOKIE,
    SESSION_COOKIE_PATH,
    AuthServiceDep,
    CurrentCoach,
    RateLimitsDep,
    SameOrigin,
)
from app.api.deps import AccountServiceDep
from app.core.config import Settings, get_settings
from app.core.errors import AppError, InvalidValueError, TooManyRequestsError
from app.core.rate_limit import RateLimiter
from app.core.security import TOKEN_LIFETIME, issue_token, normalize_email
from app.repositories.account_repository import Coach
from app.schemas.auth import AccountUpdate, CoachAccount, LoginRequest, PasswordChange
from app.schemas.errors import (
    COACH_ONLY,
    FORBIDDEN,
    NOT_FOUND,
    PUBLIC,
    TOO_MANY_REQUESTS,
    UNAUTHORIZED,
    UNAVAILABLE,
    VALIDATION,
)

router = APIRouter(prefix="/auth", tags=["Authentication"], responses=UNAVAILABLE)

SettingsDep = Annotated[Settings, Depends(get_settings)]
# login data and the current account are never stored by a browser or a proxy cache
NO_STORE = {"Cache-Control": "no-store"}


def _account(coach: Coach) -> CoachAccount:
    return CoachAccount(id=coach.id, email=coach.email, display_name=coach.display_name)


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(TOKEN_LIFETIME.total_seconds()),
        path=SESSION_COOKIE_PATH,
        secure=bool(settings.cookie_secure),
        httponly=True,
        samesite="strict",
    )


def _refuse_while_locked(failures: RateLimiter, key: str) -> None:
    wait = failures.retry_after(key)
    if wait is not None:
        minutes = max(1, round(wait / 60))
        raise TooManyRequestsError(f"Too many failed attempts; try again in {minutes} min", wait)


@router.post(
    "/login",
    response_model=CoachAccount,
    summary="Log in as a coach",
    description="Checks the e-mail (case is ignored) and the password. On success the access token "
    "is set as the HttpOnly cookie `kinetune_session` (path `/api`, SameSite=Strict, 7 days) and "
    "the body is the coach account. A wrong e-mail, a wrong password and an inactive account all "
    'answer the same 401 `invalid_credentials` ("Wrong email or password"). After 5 failed logins '
    "for one e-mail within 15 minutes, logins for it answer 429 until the oldest failure is 15 minutes old.",
    responses={**UNAUTHORIZED, **FORBIDDEN, **VALIDATION, **TOO_MANY_REQUESTS},
    dependencies=[SameOrigin],
    openapi_extra=PUBLIC,
)
async def login(
    body: LoginRequest,
    auth: AuthServiceDep,
    settings: SettingsDep,
    limits: RateLimitsDep,
    response: Response,
) -> CoachAccount:
    key = f"login:{normalize_email(body.email)}"
    _refuse_while_locked(limits.login, key)
    try:
        coach, token = await auth.login(body.email, body.password)
    except AppError as error:
        if error.status_code == 401:
            limits.login.hit(key)
        raise
    limits.login.reset(key)
    _set_session_cookie(response, token, settings)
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
    responses=COACH_ONLY,
)
async def me(coach: CurrentCoach, response: Response) -> CoachAccount:
    response.headers.update(NO_STORE)
    return _account(coach)


@router.patch(
    "/me",
    response_model=CoachAccount,
    summary="Change the coach's display name",
    description="Settings. Only `display_name` can change; the e-mail is read-only. Spaces at the ends "
    "are removed and inner runs of spaces become one.",
    responses={**COACH_ONLY, **NOT_FOUND, **VALIDATION},
)
async def update_me(
    body: AccountUpdate, coach: CurrentCoach, accounts: AccountServiceDep, response: Response
) -> CoachAccount:
    response.headers.update(NO_STORE)
    return _account(await accounts.change_display_name(coach, body.display_name))


@router.put(
    "/me/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the coach's password",
    description="Settings. Needs the current password; the new one has 10–256 characters and differs "
    "from the current one. Every other session of the account is logged out (tokens issued before "
    "the change are refused); this browser gets a new session cookie. A wrong current password "
    "counts as a failed login for the coach's e-mail (429 after 5 in 15 minutes).",
    responses={**COACH_ONLY, **NOT_FOUND, **VALIDATION},
)
async def change_password(
    body: PasswordChange,
    coach: CurrentCoach,
    accounts: AccountServiceDep,
    settings: SettingsDep,
    limits: RateLimitsDep,
) -> Response:
    key = f"login:{coach.email}"
    _refuse_while_locked(limits.login, key)
    try:
        updated = await accounts.change_password(coach, body.current_password, body.new_password)
    except InvalidValueError as error:
        if error.details and error.details[0]["location"] == "body.current_password":
            limits.login.hit(key)
        raise
    response = Response(status_code=status.HTTP_204_NO_CONTENT, headers=NO_STORE)
    _set_session_cookie(response, issue_token(updated.id, settings.jwt_secret, datetime.now(UTC)), settings)
    return response
