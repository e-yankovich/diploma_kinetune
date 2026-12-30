"""Application settings. Every value comes from environment variables (no hard-coded configuration)."""

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """Read from the environment; names are case-insensitive (DB_HOST -> db_host).

    The database password comes either from DB_PASSWORD or, in production,
    from a file named by DB_PASSWORD_FILE (a Docker secret in /run/secrets).
    """

    model_config = SettingsConfigDict(extra="ignore")

    db_host: str
    db_port: int = 5432
    db_name: str
    db_user: str
    db_password: str = ""
    db_password_file: Path | None = None

    # "production" requires the token key and sets the Secure cookie (docker-compose.prod.yml)
    app_env: Literal["development", "production"] = "development"

    # Key that signs the coach access tokens (JWT, HS256): JWT_SECRET or, in
    # production, a file named by JWT_SECRET_FILE (Docker secret). Required in
    # production; in development an empty value means a random key per start
    # (every coach is logged out when the backend restarts).
    jwt_secret: str = ""
    jwt_secret_file: Path | None = None
    # Secure flag of the session cookie (sent only over HTTPS; browsers also
    # accept it on http://localhost). Empty = on in production, off otherwise.
    cookie_secure: bool | None = None

    # Key of the OpenAI API for the recommendation agent: OPENAI_API_KEY or, in
    # production, a file named by OPENAI_API_KEY_FILE (Docker secret). Empty
    # (also an empty file) = no AI: only the recommendations of the rules.
    openai_api_key: str = ""
    openai_api_key_file: Path | None = None
    openai_model: str = "gpt-6.1-terra"
    # more effort = more reasoning: slower and more expensive
    openai_effort: Literal["none", "low", "medium", "high"] = "low"

    @field_validator("openai_model", "openai_effort", mode="before")
    @classmethod
    def _empty_means_default(cls, value: object, info: ValidationInfo) -> object:
        return cls.model_fields[info.field_name].default if value == "" else value

    @field_validator("cookie_secure", mode="before")
    @classmethod
    def _empty_means_none(cls, value: object) -> object:
        # Compose passes an unset variable as an empty string
        return None if value == "" else value

    @model_validator(mode="after")
    def _jwt_secret(self) -> "Settings":
        if self.jwt_secret_file is not None:
            if self.jwt_secret:
                raise ValueError("set JWT_SECRET or JWT_SECRET_FILE, not both")
            self.jwt_secret = self.jwt_secret_file.read_text(encoding="utf-8").strip()
        if not self.jwt_secret:
            if self.app_env == "production":
                raise ValueError("JWT_SECRET or JWT_SECRET_FILE must be set in production")
            logging.getLogger(__name__).warning("JWT_SECRET is not set: using a random key until restart")
            self.jwt_secret = secrets.token_urlsafe(48)
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters long")
        if self.cookie_secure is None:
            self.cookie_secure = self.app_env == "production"
        return self

    @model_validator(mode="after")
    def _openai_key_from_file(self) -> "Settings":
        if self.openai_api_key_file is not None:
            if self.openai_api_key:
                raise ValueError("set OPENAI_API_KEY or OPENAI_API_KEY_FILE, not both")
            self.openai_api_key = self.openai_api_key_file.read_text(encoding="utf-8")
        self.openai_api_key = self.openai_api_key.strip()
        return self

    @model_validator(mode="after")
    def _password_from_file(self) -> "Settings":
        if self.db_password_file is not None:
            if self.db_password:
                raise ValueError("set DB_PASSWORD or DB_PASSWORD_FILE, not both")
            # a trailing newline of the file is not part of the password
            self.db_password = self.db_password_file.read_text(encoding="utf-8").rstrip("\r\n")
        if not self.db_password:
            raise ValueError("the database password is empty: set DB_PASSWORD or DB_PASSWORD_FILE")
        return self

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
