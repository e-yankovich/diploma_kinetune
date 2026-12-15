"""Application errors raised by the service layer."""


class AppError(Exception):
    """Base class: every subclass maps to one HTTP status and error code."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, details: list[dict] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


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
