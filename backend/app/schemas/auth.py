"""API data models of the coach login (plan step 6)."""

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254, examples=["laura@kinetune.test"])
    # an upper bound keeps the hashing work of one request small
    password: str = Field(min_length=1, max_length=256, examples=["Test-Only-2026!"])


class CoachAccount(BaseModel):
    """The logged-in coach. The e-mail is shown read-only in Settings."""

    id: int = Field(examples=[2])
    email: str = Field(examples=["laura@kinetune.test"])
    display_name: str = Field(examples=["Laura"])
