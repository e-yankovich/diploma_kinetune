"""The current coach of a request: one dependency for every coach endpoint (NFR5).

Until authentication is built (development plan, step 6) this is a stub: it
returns the coach account named by DEV_COACH_ID and ignores the token. In
production DEV_COACH_ID cannot be set (app.core.config), so every coach
endpoint answers 401 there. Step 6 replaces the body of get_current_coach
with the token check; the routes do not change.
"""

from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps import AccountRepositoryDep
from app.core.config import Settings, get_settings
from app.core.errors import UnauthorizedError
from app.repositories.account_repository import Coach

# Declares the bearer scheme in the OpenAPI document, so every coach
# operation is marked as protected from the start.
bearer = HTTPBearer(
    scheme_name="bearerAuth",
    description="Coach access token (login comes in a later version; the prototype uses a fixed coach)",
    auto_error=False,
)


async def get_current_coach(
    accounts: AccountRepositoryDep,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> Coach:
    del credentials  # not checked by the stub (step 6)
    if settings.dev_coach_id is not None:
        coach = await accounts.get_active_coach(settings.dev_coach_id)
        if coach is not None:
            return coach
    raise UnauthorizedError("Authentication required")


CurrentCoach = Annotated[Coach, Depends(get_current_coach)]
