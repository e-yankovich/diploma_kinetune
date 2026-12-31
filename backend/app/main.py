"""FastAPI application factory."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.api.openapi import use_examples
from app.api.v1 import auth, checkin, exercises, groups, plans, sessions
from app.core.config import get_settings
from app.core.error_handlers import register_error_handlers
from app.core.logging import RequestLogMiddleware, configure_logging
from app.core.metrics import APP_INFO, METRICS_PATH, MetricsMiddleware, metrics_endpoint
from app.core.rate_limit import RateLimits

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Connects the language model of the agent when a key is configured."""
    settings = get_settings()
    if not settings.openai_api_key:
        yield
        return
    # imported here: without a key the library takes no memory
    from app.services.llm_openai import OpenAiClient

    client = OpenAiClient(settings.openai_api_key, settings.openai_model, settings.openai_effort)
    app.state.llm = client
    yield
    await client.close()


def create_app() -> FastAPI:
    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
    app = FastAPI(
        lifespan=lifespan,
        title="Kinetune API",
        version="0.18.0",
        description=(
            "Hybrid recommendation system for adapting group training plans. For the coach (login "
            "needed): account settings, the exercise library, training plans with the plan check, "
            "sessions with aggregated check-in counts, recommendations by rules and by the agent, "
            "the class plan and the group history. For participants (public): the anonymous "
            "check-in form. Guides and more examples: docs/api/ in the repository."
        ),
        openapi_tags=[
            {"name": "Authentication", "description": "Coach login and logout (session cookie)"},
            {
                "name": "Exercise library",
                "description": "Exercises, families and the two exercise graphs (coach only)",
            },
            {"name": "Plans", "description": "The coach's training plans (coach only)"},
            {
                "name": "Sessions",
                "description": "Classes: check-in, recommendations and the class plan (coach only)",
            },
            {
                "name": "Groups",
                "description": "History of a group, counts only (coach only)",
            },
            {"name": "Check-in", "description": "The participant's anonymous check-in form (public)"},
            {"name": "Health", "description": "Service and database status"},
        ],
    )
    # per coach account and per login e-mail, in this process (app.core.rate_limit)
    app.state.rate_limits = RateLimits()
    # the language model of the agent; None without a key (lifespan): only the Rules set
    app.state.llm = None
    app.state.agent_tasks = set()
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(MetricsMiddleware)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(exercises.router, prefix=API_PREFIX)
    app.include_router(plans.router, prefix=API_PREFIX)
    app.include_router(sessions.router, prefix=API_PREFIX)
    app.include_router(groups.router, prefix=API_PREFIX)
    app.include_router(checkin.router, prefix=API_PREFIX)
    # Prometheus metrics: operational endpoint, not part of the public API
    app.add_route(METRICS_PATH, metrics_endpoint, methods=["GET"], include_in_schema=False)
    use_examples(app, API_PREFIX)
    APP_INFO.labels(app.version).set(1)
    return app


app = create_app()
