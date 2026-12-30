"""Application errors raised by the service layer."""


class AppError(Exception):
    """Base class: every subclass maps to one HTTP status and error code."""

    status_code = 500
    code = "internal_error"
    headers: dict[str, str] | None = None

    def __init__(self, message: str, details: list[dict] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


class InvalidCredentialsError(UnauthorizedError):
    """Login failed. One message for a wrong e-mail and a wrong password (no account enumeration)."""

    code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("Wrong email or password")


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class OriginNotAllowedError(ForbiddenError):
    """A state-changing request sent by a page of another site (CSRF protection)."""

    code = "origin_not_allowed"

    def __init__(self) -> None:
        super().__init__("The request comes from another site")


class TooManyRequestsError(AppError):
    """A rate limit is reached (per coach account, or failed logins per e-mail). No IP addresses."""

    status_code = 429
    code = "too_many_requests"

    def __init__(self, message: str, retry_after: float) -> None:
        super().__init__(message)
        self.headers = {"Retry-After": str(max(1, int(retry_after + 0.999)))}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """The request is valid, but the current state of the data does not allow it."""

    status_code = 409
    code = "conflict"


class PlanLockedError(ConflictError):
    code = "plan_locked"

    def __init__(self, plan_id: int) -> None:
        super().__init__(
            f"Plan {plan_id} is locked: the check-in of a session that uses it is closed; "
            "duplicate it to make changes"
        )


class TargetDurationMissingError(ConflictError):
    code = "target_duration_missing"

    def __init__(self, plan_id: int) -> None:
        super().__init__(f"Set the target duration of plan {plan_id} first")


class PreconditionFailedError(AppError):
    """If-Match does not match: the resource was changed by another request (optimistic lock)."""

    status_code = 412
    code = "plan_changed"


class InvalidValueError(AppError):
    """A well-formed value that a rule does not allow, e.g. an inactive exercise (422)."""

    status_code = 422
    code = "validation_error"

    def __init__(self, location: str, message: str) -> None:
        super().__init__("Invalid request", [{"location": location, "message": message}])


class PlanNotReadyError(ConflictError):
    """Sessions use only ready plans (status reviewed), so BR1–BR8 always ran first."""

    code = "plan_not_ready"

    def __init__(self, plan_id: int) -> None:
        super().__init__(f"Plan {plan_id} is not ready; finish the plan first")


class SessionNotEditableError(ConflictError):
    code = "session_not_editable"


class SessionDateFixedError(ConflictError):
    code = "session_date_fixed"

    def __init__(self, session_id: int) -> None:
        super().__init__(
            f"Session {session_id} already has check-ins: its date is fixed, "
            "only the time on the same day can change"
        )


class SessionHasCheckinsError(ConflictError):
    code = "session_has_checkins"

    def __init__(self, session_id: int) -> None:
        super().__init__(f"Session {session_id} already has check-ins and cannot be deleted")


class CheckinClosedError(ConflictError):
    code = "checkin_closed"

    def __init__(self, session_id: int | None = None) -> None:
        # the public check-in form does not reveal the session id
        if session_id is None:
            super().__init__("This check-in is closed")
        else:
            super().__init__(f"The check-in of session {session_id} is already closed")


class CheckinFullError(ConflictError):
    """At most MAX_CHECKINS check-ins per session (decided 15 Dec 2026, as the NFR load target)."""

    code = "checkin_full"

    def __init__(self) -> None:
        super().__init__("This check-in has received the maximum number of answers")


class AlreadyDecidedError(ConflictError):
    """A recommendation has one decision; to change it the coach undoes it first (T4)."""

    code = "already_decided"

    def __init__(self, recommendation_id: int) -> None:
        super().__init__(f"Recommendation {recommendation_id} already has a decision; undo it first")


class RecommendationsUndecidedError(ConflictError):
    """Finish preparation needs a decision on every recommendation, warnings too (DQ32)."""

    code = "recommendations_undecided"

    def __init__(self, count: int) -> None:
        noun = "recommendation has" if count == 1 else "recommendations have"
        super().__init__(f"{count} {noun} no decision yet")


class DecisionsExistError(ConflictError):
    """A new number present recalculates the recommendations and deletes the decisions:
    the coach confirms it first (confirm_recalculation)."""

    code = "decisions_exist"

    def __init__(self, session_id: int) -> None:
        super().__init__(
            f"Session {session_id} has decisions that a new number of participants would delete; "
            "send confirm_recalculation: true to go on"
        )


class NothingToRecommendError(ConflictError):
    """The agent chooses for the places that the rules found; without them it has no work."""

    code = "nothing_to_recommend"

    def __init__(self, session_id: int) -> None:
        super().__init__(f"Session {session_id} has no recommendations, so there is nothing to choose")


class AgentRunningError(ConflictError):
    code = "agent_running"

    def __init__(self, session_id: int) -> None:
        super().__init__(f"The agent is already working on session {session_id}")


class AiDecisionsExistError(ConflictError):
    """A new AI set replaces the present one with its decisions: the coach confirms it first."""

    code = "decisions_exist"

    def __init__(self, session_id: int) -> None:
        super().__init__(
            f"Session {session_id} has decisions on the AI set that a new set would delete; "
            "send confirm_replace: true to go on"
        )


class AiSetMissingError(ConflictError):
    code = "ai_set_missing"

    def __init__(self, session_id: int) -> None:
        super().__init__(f"Session {session_id} has no AI set of recommendations")


class AiUnavailableError(AppError):
    """No language model is configured; the Rules set works without it (NFR9)."""

    status_code = 503
    code = "ai_unavailable"

    def __init__(self) -> None:
        super().__init__("AI recommendations are not available")
