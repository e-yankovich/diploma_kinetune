"""The public check-in form (US3.2, US3.3): anonymous, voluntary, no account.

The link works from the creation of the session until the coach closes the
check-in (decided 15 Dec 2026), for at most MAX_CHECKINS answers. No personal
data is read or stored: no name, no contact, no IP address, no free text
(LR1, NFR7). A repeated answer is prevented only by a flag in the browser.
"""

from app.core.errors import CheckinClosedError, CheckinFullError, InvalidValueError, NotFoundError
from app.models.session import MAX_CHECKINS
from app.repositories.checkin_repository import CheckinRepository, TokenSession
from app.schemas.checkin import (
    CheckinBodyArea,
    CheckinCreate,
    CheckinForm,
    CheckinFormStatus,
)
from app.schemas.session import SessionStatus


def _accepts(session: TokenSession) -> bool:
    return session.status == SessionStatus.OPEN and session.checkin_count < MAX_CHECKINS


class CheckinService:
    def __init__(self, repository: CheckinRepository) -> None:
        self._repo = repository

    async def _session(self, token: str, *, lock: bool = False) -> TokenSession:
        session = await self._repo.find_session(token, lock=lock)
        if session is None:
            # the same answer for every unknown token: nothing about other sessions is revealed
            raise NotFoundError("This check-in link does not exist")
        return session

    async def get_form(self, token: str) -> CheckinForm:
        session = await self._session(token)
        areas = await self._repo.form_body_areas()
        return CheckinForm(
            status=CheckinFormStatus.OPEN if _accepts(session) else CheckinFormStatus.CLOSED,
            coach_name=session.coach_name,
            starts_at=session.starts_at,
            body_areas=[
                CheckinBodyArea(id=a.id, code=a.code, name_en=a.name_en, name_ru=a.name_ru) for a in areas
            ],
        )

    async def submit(self, token: str, data: CheckinCreate) -> None:
        session = await self._session(token, lock=True)
        if session.status != SessionStatus.OPEN:
            raise CheckinClosedError()
        if session.checkin_count >= MAX_CHECKINS:
            raise CheckinFullError()
        allowed = {a.id for a in await self._repo.form_body_areas()}
        areas = sorted(set(data.discomfort))
        if any(area not in allowed for area in areas):
            raise InvalidValueError("body.discomfort", "Only body parts of the check-in form can be chosen")
        await self._repo.add_checkin(
            session.id,
            {"energy": data.energy.value, "poor_sleep": data.poor_sleep, "language": data.language.value},
            areas,
        )
        await self._repo.commit()
