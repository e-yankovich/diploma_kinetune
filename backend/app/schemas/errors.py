"""Error response model: every error of the API has this JSON body."""

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    location: str = Field(examples=["query.difficulty"])
    message: str = Field(examples=["Input should be less than or equal to 3"])


class ErrorBody(BaseModel):
    code: str = Field(description="Stable machine-readable code", examples=["not_found"])
    message: str = Field(description="Human-readable message", examples=["Exercise 9999 does not exist"])
    details: list[ErrorDetail] | None = Field(default=None, description="Only for validation_error")
    request_id: str | None = Field(
        default=None, description="Also sent in the X-Request-ID header; quote it when reporting a problem"
    )


class ErrorResponse(BaseModel):
    error: ErrorBody


# reusable "responses" blocks for the OpenAPI description of the routers
NOT_FOUND = {404: {"model": ErrorResponse, "description": "The resource does not exist"}}
VALIDATION = {422: {"model": ErrorResponse, "description": "Invalid parameter or request body"}}
UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "No valid coach authentication"}}
FORBIDDEN = {
    403: {
        "model": ErrorResponse,
        "description": "POST, PUT, PATCH or DELETE sent by a page of another site (origin_not_allowed)",
    }
}
CONFLICT = {
    409: {"model": ErrorResponse, "description": "The current state does not allow it (e.g. plan_locked)"}
}
PRECONDITION_FAILED = {
    412: {"model": ErrorResponse, "description": "If-Match does not match: changed by another request"}
}
TOO_MANY_REQUESTS = {
    429: {"model": ErrorResponse, "description": "Rate limit reached; see the Retry-After header"}
}
UNAVAILABLE = {503: {"model": ErrorResponse, "description": "The database is not available"}}

# every coach operation: no session, another site, rate limit per coach account
COACH_ONLY = {**UNAUTHORIZED, **FORBIDDEN, **TOO_MANY_REQUESTS}

# Public operations are marked so explicitly in the specification. Coach
# operations get the cookie scheme from their CurrentCoach dependency (app.api.auth).
PUBLIC = {"security": []}
