"""Structured (JSON) logging to stdout.

Privacy (NFR7, LR1): client IP addresses are never logged. The uvicorn
access log (which contains the client address) is switched off; requests are
logged by RequestLogMiddleware with method, path, status and duration only.
"""

import json
import logging
import re
import sys
import time
import uuid
from datetime import UTC, datetime

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"
# "color_message" is uvicorn's copy of the message with terminal colour codes
_RESERVED = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "color_message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # extra fields passed with logger.info(..., extra={...})
        entry.update({k: v for k, v in record.__dict__.items() if k not in _RESERVED})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # uvicorn's own messages (start, shutdown, errors) go through the same
    # JSON handler instead of uvicorn's plain-text handlers
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True


# a check-in token in a path (/api/v1/checkin/<token>) is the key of a session's form:
# it is not written to the logs, so log readers cannot send answers
_TOKEN_IN_PATH = re.compile(r"(?<=/checkin/)[A-Za-z0-9_-]{43}")


def mask_token(path: str) -> str:
    return _TOKEN_IN_PATH.sub("***", path)


class RequestLogMiddleware(BaseHTTPMiddleware):
    """One log line per request; passes a request id to the client for support."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        logging.getLogger("kinetune.request").info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": mask_token(request.url.path),
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
