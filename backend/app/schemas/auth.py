"""API data models of the coach login (plan step 6)."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.security import PASSWORD_MAX_LENGTH


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254, examples=["laura@kinetune.test"])
    # an upper bound keeps the hashing work of one request small
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH, examples=["Test-Only-2026!"])


class CoachAccount(BaseModel):
    """The logged-in coach. The e-mail is shown read-only in Settings."""

    id: int = Field(examples=[2])
    email: str = Field(examples=["laura@kinetune.test"])
    display_name: str = Field(examples=["Laura"])


class AccountUpdate(BaseModel):
    """Settings: the e-mail is read-only, so it is not a field (an unknown field is 422)."""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(
        max_length=200, examples=["Laura"], description="1–80 characters after trimming"
    )


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    # the length rule is checked by the service (one message for Settings and the account script)
    new_password: str = Field(max_length=1024, description="10–256 characters, not only spaces")
