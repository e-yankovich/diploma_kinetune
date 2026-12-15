"""Unit tests of settings, JSON logging and error classes."""

import json
import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.core.logging import JsonFormatter, configure_logging


class TestSettings:
    def test_reads_environment_and_escapes_the_password(self, monkeypatch):
        monkeypatch.setenv("DB_HOST", "db")
        monkeypatch.setenv("DB_NAME", "kinetune")
        monkeypatch.setenv("DB_USER", "kinetune_api")
        monkeypatch.setenv("DB_PASSWORD", "p@ss/word")
        url = Settings().database_url
        assert url.host == "db" and url.port == 5432 and url.password == "p@ss/word"
        assert "p%40ss%2Fword" in url.render_as_string(hide_password=False)

    def test_missing_database_settings_fail_fast(self, monkeypatch):
        for name in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_PASSWORD_FILE"):
            monkeypatch.delenv(name, raising=False)
        with pytest.raises(ValidationError):
            Settings()

    def set_connection(self, monkeypatch):
        monkeypatch.setenv("DB_HOST", "db")
        monkeypatch.setenv("DB_NAME", "kinetune")
        monkeypatch.setenv("DB_USER", "kinetune_api")
        monkeypatch.delenv("DB_PASSWORD", raising=False)
        monkeypatch.delenv("DB_PASSWORD_FILE", raising=False)

    def test_reads_the_password_from_a_secret_file(self, monkeypatch, tmp_path):
        self.set_connection(monkeypatch)
        secret = tmp_path / "api_password"
        secret.write_text("s3cret/pw\n", encoding="utf-8")
        monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
        assert Settings().db_password == "s3cret/pw"

    def test_empty_password_fails_fast(self, monkeypatch):
        self.set_connection(monkeypatch)
        monkeypatch.setenv("DB_PASSWORD", "")
        with pytest.raises(ValidationError, match="password is empty"):
            Settings()

    def test_password_and_password_file_together_are_rejected(self, monkeypatch, tmp_path):
        self.set_connection(monkeypatch)
        secret = tmp_path / "api_password"
        secret.write_text("a", encoding="utf-8")
        monkeypatch.setenv("DB_PASSWORD", "b")
        monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
        with pytest.raises(ValidationError, match="not both"):
            Settings()

    def test_empty_dev_coach_means_no_coach(self, monkeypatch):
        self.set_connection(monkeypatch)
        monkeypatch.setenv("DB_PASSWORD", "x")
        monkeypatch.setenv("DEV_COACH_ID", "")
        assert Settings().dev_coach_id is None
        monkeypatch.setenv("DEV_COACH_ID", "2")
        assert Settings().dev_coach_id == 2

    def test_dev_coach_is_refused_in_production(self, monkeypatch):
        self.set_connection(monkeypatch)
        monkeypatch.setenv("DB_PASSWORD", "x")
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.delenv("DEV_COACH_ID", raising=False)
        assert Settings().dev_coach_id is None
        monkeypatch.setenv("DEV_COACH_ID", "2")
        with pytest.raises(ValidationError, match="must not be set in production"):
            Settings()


class TestJsonFormatter:
    def make_record(self, **extra) -> logging.LogRecord:
        record = logging.makeLogRecord({"name": "kinetune.test", "levelname": "INFO", "msg": "request"})
        for key, value in extra.items():
            setattr(record, key, value)
        return record

    def test_outputs_one_json_object_with_extra_fields(self):
        line = JsonFormatter().format(self.make_record(status=200, path="/health"))
        entry = json.loads(line)
        assert entry["message"] == "request" and entry["level"] == "INFO"
        assert entry["status"] == 200 and entry["path"] == "/health"
        assert "time" in entry

    def test_includes_the_exception(self):
        try:
            raise ValueError("boom")
        except ValueError:
            import sys

            record = self.make_record()
            record.exc_info = sys.exc_info()
        entry = json.loads(JsonFormatter().format(record))
        assert "ValueError: boom" in entry["exception"]


def test_uvicorn_messages_use_the_json_handler():
    plain = logging.StreamHandler()
    logging.getLogger("uvicorn.error").handlers = [plain]
    logging.getLogger("uvicorn.error").propagate = False
    configure_logging("INFO")
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        assert uvicorn_logger.handlers == [] and uvicorn_logger.propagate
    assert isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)
    assert logging.getLogger("uvicorn.access").disabled


def test_error_classes_carry_status_and_code():
    assert (NotFoundError("x").status_code, NotFoundError("x").code) == (404, "not_found")
    assert (AppError("x").status_code, AppError("x").message) == (500, "x")
