"""API data models of the public check-in form (US3.2, US3.3).

A check-in has no personal data: no name, no contact, no free text (LR1, NFR7).
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# the token created with the session (secrets.token_urlsafe(32)); the same pattern as the DB CHECK
TOKEN_PATTERN = r"^[A-Za-z0-9_-]{43}$"


class Energy(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class FormLanguage(StrEnum):
    EN = "en"
    RU = "ru"


class CheckinFormStatus(StrEnum):
    OPEN = "open"  # answers are accepted
    CLOSED = "closed"  # the coach closed the check-in, or it already has the maximum of answers


class CheckinBodyArea(BaseModel):
    id: int
    code: str
    name_en: str
    name_ru: str


class CheckinForm(BaseModel):
    """What the participant's form shows: the coach and the start of the class.
    No group name (decided 15 Dec 2026), no session id, no counts."""

    status: CheckinFormStatus
    coach_name: str = Field(description="Display name of the coach")
    starts_at: datetime
    body_areas: list[CheckinBodyArea] = Field(description="The body parts the form asks about, in body order")


class CheckinCreate(BaseModel):
    """One anonymous answer. Repeated answers are prevented only in the browser (localStorage)."""

    model_config = ConfigDict(extra="forbid")

    energy: Energy
    poor_sleep: bool
    discomfort: Annotated[
        list[Annotated[int, Field(gt=0)]],
        Field(max_length=10, description="Ids of the body areas with discomfort; empty = none"),
    ] = []
    language: FormLanguage = Field(description="Language the form was filled in")
