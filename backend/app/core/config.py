"""Application settings. Every value comes from environment variables (no hard-coded configuration)."""

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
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
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
