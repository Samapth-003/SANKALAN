"""The output contract. docs/API.md describes it; SCHEMA_VERSION changes when it does."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .errors import FailureCategory

SCHEMA_VERSION = "2.0"


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Status(StrEnum):
    OK = "ok"  # every requested field was found
    PARTIAL = "partial"  # something was found, something is missing
    MISSING = "missing"  # the page was read, the information is not there
    BLOCKED = "blocked"  # the website or a safety rule refused access
    FAILED = "failed"  # the page could not be read


class Method(StrEnum):
    FEED = "feed"
    JSON_LD = "json_ld"
    META = "meta"
    SEMANTIC_HTML = "semantic_html"
    LAYOUT = "layout"
    PAGE_TITLE = "page_title"
    LABEL = "label"
    DATA = "data"
    PDF = "pdf"
    REPEATED_LINKS = "repeated_links"


class Evidence(_Model):
    """Where a value came from, precisely enough to look it up again."""

    source_url: str
    document_sha256: str = Field(description="Hash of the exact bytes that were read.")
    xpath: str | None = Field(default=None, description="The element, for web pages and feeds.")
    attribute: str | None = Field(default=None, description="Set when the value is an attribute of the element.")
    json_pointer: str | None = Field(
        default=None, description="The place in JSON, in JSON-LD, in a CSV file (/row/column) or in a PDF's lines."
    )
    page: int | None = Field(default=None, description="The page of a PDF, counted from 1.")
    rendered: bool = Field(
        default=False, description="True when JavaScript built the page, so the hash is of the built page."
    )
    transform: str = Field(description="How the text at this place becomes the value.")
    text: str = Field(description="The text at this place, cut to 300 characters.")


class FieldValue(_Model):
    value: str
    method: Method
    evidence: Evidence
    verified: bool = Field(
        default=False, description="The value was derived a second time from the evidence and was the same."
    )
    agrees: list[Method] = Field(default_factory=list, description="Other methods that found the same value.")
    differs: list[Method] = Field(default_factory=list, description="Other methods that found another value.")


class Published(FieldValue):
    precision: Literal["date", "datetime"]
    timezone_stated: bool = Field(description="False means that the website gave no time zone; none was assumed.")


class MissingField(_Model):
    field: str
    reason: str


class Duplicate(_Model):
    status: Literal["unique", "duplicate"]
    of: int | None = Field(default=None, description="Index of the first record with the same address or content.")
    matched_on: Literal["url", "content"] | None = None


class Record(_Model):
    source_url: str
    fields: dict[str, FieldValue]
    published: Published | None = None
    missing: list[MissingField] = Field(default_factory=list)
    duplicate: Duplicate = Field(default_factory=lambda: Duplicate(status="unique"))
    content_sha256: str


class Failure(_Model):
    category: FailureCategory
    message: str
    url: str | None = None
    http_status: int | None = None


class Step(_Model):
    name: str
    outcome: Literal["done", "skipped", "failed"]
    detail: str = ""
    duration_ms: float


class Validation(_Model):
    status: Literal["passed", "failed", "not_run"]
    fields_checked: int = 0
    fields_rejected: int = Field(default=0, description="Values dropped because their evidence did not hold.")


class ExtractionResult(_Model):
    schema_version: str = SCHEMA_VERSION
    task_id: str
    status: Status
    instruction: str
    requested_url: str
    final_url: str | None = None
    retrieved_at: datetime | None = None
    method: Method | None = Field(default=None, description="The method that found the records.")
    records: list[Record] = Field(default_factory=list)
    validation: Validation = Field(default_factory=lambda: Validation(status="not_run"))
    confidence: None = Field(
        default=None,
        description="Always null so far: no calibrated estimate exists yet, and none is made up.",
    )
    missing: list[MissingField] = Field(default_factory=list)
    errors: list[Failure] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    steps: list[Step] = Field(default_factory=list)
    requests_made: int = 0
    bytes_read: int = 0
    duration_ms: float = 0
