"""Public check-in endpoints (US3.2, US3.3): the participant's form behind the QR code.

Public: no account and no token header; the random check-in token in the path
is the only key. Anonymous: nothing identifies the participant, and the
client address is never logged (NFR7, LR1). There is no limit per IP address
(decided 23 Nov 2026); a session accepts answers only while its check-in is
open, and at most 30 of them.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.api.deps import CheckinServiceDep
from app.schemas.checkin import TOKEN_PATTERN, CheckinCreate, CheckinForm
from app.schemas.errors import CONFLICT, NOT_FOUND, PUBLIC, UNAVAILABLE, VALIDATION

router = APIRouter(tags=["Check-in"], responses={**NOT_FOUND, **VALIDATION, **UNAVAILABLE})

Token = Annotated[
    str, Path(pattern=TOKEN_PATTERN, description="The check-in token of the session (from the QR code)")
]


@router.get(
    "/checkin/{token}",
    response_model=CheckinForm,
    summary="The check-in form of a session",
    description="The coach's name, the start of the class and the body parts the form asks about "
    "(names in English and Russian). `status` is `closed` when the coach has closed the check-in "
    "or the session already has 30 answers. No group name, no session id, no counts, no data of "
    "other participants.",
    openapi_extra=PUBLIC,
)
async def get_form(service: CheckinServiceDep, token: Token) -> CheckinForm:
    return await service.get_form(token)


@router.post(
    "/checkin/{token}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Send one anonymous check-in",
    description="Energy, poor sleep and the body parts with discomfort. Nothing identifies the "
    "participant; the answer cannot be read back or changed. A repeated answer from the same phone "
    "is prevented by the form (a flag in the browser), not by the server. `409 checkin_closed`: the "
    "coach has closed the check-in; `409 checkin_full`: the session already has 30 answers.",
    responses={**CONFLICT},
    openapi_extra=PUBLIC,
)
async def submit(service: CheckinServiceDep, token: Token, data: CheckinCreate) -> Response:
    await service.submit(token, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
