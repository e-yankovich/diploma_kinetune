"""Prometheus metrics of the API.

GET /metrics returns the metrics in the Prometheus text format. It is an
operational endpoint: not part of the public API (hidden from OpenAPI) and
not proxied by nginx; Prometheus reads it inside the Docker network.

Privacy (NFR7): the labels are the HTTP method, the route template (never the
concrete URL, never a client address) and the status code.
"""

import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

METRICS_PATH = "/metrics"

REQUESTS = Counter(
    "kinetune_http_requests_total",
    "HTTP requests handled by the API",
    ["method", "path", "status"],
)
DURATION = Histogram(
    "kinetune_http_request_duration_seconds",
    "Time to handle an HTTP request",
    ["method", "path"],
    # the NFR targets: plan check <= 1 s, recommendations <= 3 s (<= 8 s with LLM)
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
IN_PROGRESS = Gauge("kinetune_http_requests_in_progress", "HTTP requests being handled")
APP_INFO = Gauge("kinetune_app_info", "Version of the running API", ["version"])


def route_template(request: Request) -> str:
    """The route of the request with its parameters as placeholders,
    e.g. /api/v1/exercises/{exercise_id}; 'unmatched' for unknown paths, so
    random URLs (404) cannot create new label values."""
    if request.scope.get("route") is None:
        return "unmatched"
    params = {str(value): name for name, value in request.path_params.items()}
    segments = request.url.path.split("/")
    return "/".join(f"{{{params[s]}}}" if s in params else s for s in segments)


class MetricsMiddleware(BaseHTTPMiddleware):
    """Counts every request and measures its duration (except /metrics itself)."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path == METRICS_PATH:
            return await call_next(request)
        started = time.perf_counter()
        IN_PROGRESS.inc()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            IN_PROGRESS.dec()
            path = route_template(request)
            REQUESTS.labels(request.method, path, str(status)).inc()
            DURATION.labels(request.method, path).observe(time.perf_counter() - started)


def metrics_endpoint(_: Request) -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
