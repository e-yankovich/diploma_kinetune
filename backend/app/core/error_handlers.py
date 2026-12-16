"""Global error handling: every error is returned as JSON with a proper HTTP status.

Body: {"error": {"code": "...", "message": "...", "details": [...]?, "request_id": "..."}}
"""

import logging
import socket

from asyncpg.exceptions import PostgresConnectionError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError

logger = logging.getLogger("kinetune.errors")

# Errors that mean "the database cannot be reached" -> 503. SQLAlchemy wraps
# errors of a running connection (OperationalError, InterfaceError); asyncpg
# raises the network errors of a new connection as they are: connection
# refused, host name not found (database container stopped), timeout.
DATABASE_UNAVAILABLE = (
    OperationalError,
    InterfaceError,
    PostgresConnectionError,
    ConnectionError,
    socket.gaierror,
    TimeoutError,
)


def _body(request: Request, code: str, message: str, details: list | None = None) -> dict:
    error: dict = {"code": code, "message": message}
    if details:
        error["details"] = details
    error["request_id"] = getattr(request.state, "request_id", None)
    return {"error": error}


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_body(request, exc.code, exc.message, exc.details),
        headers=exc.headers,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"location": ".".join(str(p) for p in err["loc"]), "message": err["msg"]} for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422, content=_body(request, "validation_error", "Invalid request", details)
    )


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = "not_found" if exc.status_code == 404 else "http_error"
    return JSONResponse(status_code=exc.status_code, content=_body(request, code, str(exc.detail)))


async def database_unavailable_handler(request: Request, exc: OperationalError) -> JSONResponse:
    logger.error("database unavailable", exc_info=exc)
    return JSONResponse(
        status_code=503, content=_body(request, "service_unavailable", "The database is not available")
    )


# SQLSTATE of a database error -> HTTP answer (docs/database/data_integrity_and_transactions.md §3.5).
# The services check the rules first, so these are the last line of defence:
# the database triggers and constraints still refuse what the services missed.
RETRY_LATER = {"40001", "40P01", "55P03", "57014"}  # serialization, deadlock, lock or statement timeout
CONFLICT = {"23505": "The value is already used", "23503": "The record is referenced or does not exist"}


def sqlstate(exc: DBAPIError) -> str | None:
    """SQLSTATE of the driver error (asyncpg via SQLAlchemy's adapter)."""
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def _rule_message(exc: DBAPIError) -> str:
    # a trigger message (RAISE EXCEPTION in db/*.sql) is written for people and has no data in it
    cause = getattr(exc.orig, "__cause__", None)
    return getattr(cause, "message", None) or "The change breaks a data rule"


async def database_error_handler(request: Request, exc: DBAPIError) -> JSONResponse:
    state = sqlstate(exc)
    if state in RETRY_LATER:
        logger.warning("database busy", extra={"sqlstate": state})
        return JSONResponse(
            status_code=503, content=_body(request, "service_unavailable", "Busy, please try again")
        )
    if state == "P0001":  # a business rule of a trigger
        logger.warning("rule refused by the database", extra={"sqlstate": state})
        return JSONResponse(status_code=409, content=_body(request, "conflict", _rule_message(exc)))
    if state in CONFLICT:
        return JSONResponse(status_code=409, content=_body(request, "conflict", CONFLICT[state]))
    if state and state[:2] in {"22", "23"}:  # data exception, other constraint (check, not null)
        return JSONResponse(
            status_code=422, content=_body(request, "validation_error", "A value is not allowed")
        )
    return await unhandled_error_handler(request, exc)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # details go to the log only; the client gets a generic message
    logger.error("unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content=_body(request, "internal_error", "Internal server error"))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    # more specific classes win: OperationalError / InterfaceError (unavailable) over DBAPIError
    for error_type in DATABASE_UNAVAILABLE:
        app.add_exception_handler(error_type, database_unavailable_handler)
    app.add_exception_handler(DBAPIError, database_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
