"""Every way an extraction can stop, each with a category that is safe to store and count."""

from enum import StrEnum


class FailureCategory(StrEnum):
    INVALID_URL = "invalid_url"
    UNSAFE_ADDRESS = "unsafe_address"
    UNSAFE_REDIRECT = "unsafe_redirect"
    ROBOTS_DISALLOWED = "robots_disallowed"
    ACCESS_DENIED = "access_denied"
    NOT_FOUND = "not_found"
    RATE_LIMITED = "rate_limited"
    SERVER_ERROR = "server_error"
    NETWORK = "network"
    TIMEOUT = "timeout"
    TOO_LARGE = "too_large"
    BUDGET_EXHAUSTED = "budget_exhausted"
    UNSUPPORTED_CONTENT = "unsupported_content"
    NEEDS_BROWSER = "needs_browser"
    PARSE = "parse"
    INTERNAL = "internal"  # a defect in DRISHTI; the log has the details


#: The website, or our own safety rules, said no. Trying again would be wrong.
BLOCKED = frozenset(
    {
        FailureCategory.UNSAFE_ADDRESS,
        FailureCategory.UNSAFE_REDIRECT,
        FailureCategory.ROBOTS_DISALLOWED,
        FailureCategory.ACCESS_DENIED,
    }
)


class DrishtiError(Exception):
    def __init__(
        self,
        category: FailureCategory,
        message: str,
        *,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.message = message
        self.status = status
        self.retry_after = retry_after
